"""Resource-limited Ollama chat client for a small CPU-only NAS."""
import asyncio
import logging
import os
import re
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class InferenceSettings:
    timeout: int = 180
    context: int = 2048
    keep_alive: str = "5m"
    concurrency: int = 1
    queue_size: int = 2
    queue_timeout: int = 20
    gpu_layers: int = 0
    threads: int = 4

    def __post_init__(self):
        if (self.timeout < 1 or self.context < 1024 or self.concurrency < 1
                or self.queue_size < 0 or self.queue_timeout < 1
                or self.gpu_layers < 0 or self.threads < 1):
            raise ValueError("Invalid Ollama resource settings; see README")

    @classmethod
    def from_env(cls):
        return cls(
            timeout=int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "180")),
            context=int(os.getenv("OLLAMA_NUM_CTX", "2048")),
            keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "5m"),
            concurrency=int(os.getenv("OLLAMA_CONCURRENCY", "1")),
            queue_size=int(os.getenv("OLLAMA_QUEUE_SIZE", "2")),
            queue_timeout=int(os.getenv("OLLAMA_QUEUE_TIMEOUT_SECONDS", "20")),
            gpu_layers=int(os.getenv("OLLAMA_GPU_LAYERS", "0")),
            threads=int(os.getenv("OLLAMA_NUM_THREADS", "4")),
        )


class InferenceError(Exception):
    def __init__(self, kind, status=None):
        self.kind = kind
        self.status = status
        super().__init__(f"Ollama failure: {kind}" + (
            f" (HTTP {status})" if status is not None else ""))

    @property
    def user_message(self):
        return {
            "busy": "My brain's busy with another request. Give me a moment and try again.",
            "timeout": "My brain took too long to respond. Try a shorter question in a moment.",
            "memory": "My AI model failed to load or stopped unexpectedly. Ask an admin to check Ollama's memory and logs.",
            "model": "My configured AI model isn't available. Ask an admin to check Ollama.",
            "empty": "I couldn't produce a final answer. Try asking again or using a shorter question.",
            "invalid": "Ollama sent an invalid response. Ask an admin to check the AI logs.",
            "server": "My AI server returned an error. Give me a moment and try again.",
            "connection": "I can't reach my AI server right now. Give me a moment and try again.",
        }[self.kind]


def final_answer(content):
    """Hide marked reasoning, including a closing-only tag from older runners."""
    if not isinstance(content, str):
        return ""
    # A closing tag without a matching opening tag means the preceding text
    # may be a reasoning trace. Discard it rather than expose it in Discord.
    content = re.sub(r"<think\s*>.*?</think\s*>", "", content,
                     flags=re.IGNORECASE | re.DOTALL)
    closing = list(re.finditer(r"</think\s*>", content, re.IGNORECASE))
    if closing:
        content = content[closing[-1].end():]
    content = re.split(r"<think\s*>", content, maxsplit=1,
                       flags=re.IGNORECASE)[0]
    return content.strip()


def bounded_messages(messages, context, num_predict):
    """Keep system/latest and the newest complete exchanges that roughly fit.

    This is a conservative estimate, not an exact model tokenizer.
    Ollama enforces the actual num_ctx window.
    """
    if len(messages) < 2:
        return list(messages)

    def cost(message):
        return (len(message["content"].encode("utf-8")) + 2) // 3 + 16

    remaining = context - num_predict - 96 - cost(messages[0]) - cost(messages[-1])
    history = list(messages[1:-1])
    kept = []
    while len(history) >= 2:
        pair = history[-2:]
        if [item["role"] for item in pair] != ["user", "assistant"]:
            break
        pair_cost = sum(map(cost, pair))
        if pair_cost > remaining:
            break
        kept[0:0] = pair
        remaining -= pair_cost
        del history[-2:]
    return [messages[0], *kept, messages[-1]]


class OllamaClient:
    def __init__(self, url, model, settings):
        self.url = url.rstrip("/")
        self.model = model
        self.settings = settings
        self._slots = asyncio.Semaphore(settings.concurrency)
        self._admitted = 0

    async def chat(self, session, messages, temperature=0.7, num_predict=350):
        config = self.settings
        # No await between checking and incrementing: atomic within one event loop.
        if self._admitted >= config.concurrency + config.queue_size:
            raise InferenceError("busy")
        self._admitted += 1
        acquired = False
        try:
            try:
                await asyncio.wait_for(self._slots.acquire(), config.queue_timeout)
                acquired = True
            except TimeoutError:
                raise InferenceError("busy") from None

            payload = {
                "model": self.model,
                "stream": False,
                "think": False,
                "keep_alive": config.keep_alive,
                "messages": bounded_messages(messages, config.context, num_predict),
                "options": {
                    "temperature": temperature,
                    "num_predict": num_predict,
                    "repeat_penalty": 1.15,
                    "num_ctx": config.context,
                    "num_gpu": config.gpu_layers,
                    "num_thread": config.threads,
                },
            }
            started = asyncio.get_running_loop().time()
            try:
                async with asyncio.timeout(config.timeout):
                    async with session.post(f"{self.url}/api/chat", json=payload) as response:
                        status = response.status
                        try:
                            body = await response.json(content_type=None)
                        except (ValueError, UnicodeError):
                            if status >= 400:
                                body = {}
                            else:
                                raise InferenceError("invalid", status) from None
                        if status >= 400:
                            detail = str(body.get("error", "") if isinstance(body, dict) else "").lower()
                            if status in (429, 503):
                                kind = "busy"
                            elif status == 404:
                                kind = "model"
                            elif any(s in detail for s in ("out of memory", "signal: killed", "runner process", "process has terminated", "failed to load model")):
                                kind = "memory"
                            else:
                                kind = "server"
                            raise InferenceError(kind, status)
                        if not isinstance(body, dict) or not isinstance(body.get("message"), dict):
                            raise InferenceError("invalid", status)
                        # Never consume message.thinking; only return filtered final content.
                        reply = final_answer(body["message"].get("content"))
                        if not reply:
                            raise InferenceError("empty")
                        log.info("Ollama model=%s elapsed=%.1fs done_reason=%s",
                                 self.model, asyncio.get_running_loop().time() - started,
                                 body.get("done_reason") if body.get("done_reason") in ("stop", "length") else "other")
                        return reply
            except TimeoutError:
                raise InferenceError("timeout") from None
            except OSError:
                raise InferenceError("connection") from None
        finally:
            if acquired:
                self._slots.release()
            self._admitted -= 1
