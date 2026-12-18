import asyncio
import unittest
from unittest.mock import patch

from ollama_client import (InferenceError, InferenceSettings, OllamaClient,
                           bounded_messages, final_answer)

MESSAGES = [{"role": "system", "content": "Dave"}, {"role": "user", "content": "Hi"}]


class Response:
    def __init__(self, status=200, body=None, gate=None):
        self.status = status
        self.body = body if body is not None else {"message": {"content": "Hello", "thinking": "secret"}}
        self.gate = gate

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def json(self, **kwargs):
        if self.gate:
            await self.gate.wait()
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


class Session:
    def __init__(self, response):
        self.response = response
        self.requests = []

    def post(self, url, json):
        self.requests.append((url, json))
        return self.response


class FilteringTests(unittest.TestCase):
    def test_filter(self):
        for content, expected in [
            ("<think>secret</think>\nHello", "Hello"),
            ("secret\n</think>\nHello", "Hello"),
            ("<THINK>secret\nmore</THINK>Hello", "Hello"),
            ("<think>unfinished", ""),
            ("Hello", "Hello"),
            ("Hello <think>unfinished", "Hello"),
        ]:
            with self.subTest(content=content):
                self.assertEqual(final_answer(content), expected)

    def test_context_preserves_system_latest_and_complete_pairs(self):
        messages = [MESSAGES[0],
                    {"role": "user", "content": "x" * 9000},
                    {"role": "assistant", "content": "old"},
                    {"role": "user", "content": "new"},
                    {"role": "assistant", "content": "recent"},
                    MESSAGES[-1]]
        self.assertEqual(bounded_messages(messages, 2048, 350),
                         [messages[0], *messages[-3:]])
        self.assertEqual(len(messages), 6)

    def test_env_override(self):
        with patch.dict("os.environ", {"OLLAMA_TIMEOUT_SECONDS": "240",
                                       "OLLAMA_NUM_CTX": "4096"}):
            settings = InferenceSettings.from_env()
        self.assertEqual((settings.timeout, settings.context), (240, 4096))

    def test_invalid_config(self):
        with self.assertRaises(ValueError):
            InferenceSettings(concurrency=0)


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_payload_and_separate_thinking(self):
        session = Session(Response())
        client = OllamaClient("http://ollama/", "qwen3:4b", InferenceSettings())
        self.assertEqual(await client.chat(session, MESSAGES), "Hello")
        url, payload = session.requests[0]
        self.assertEqual(url, "http://ollama/api/chat")
        self.assertEqual(payload["model"], "qwen3:4b")
        self.assertIs(payload["think"], False)
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["keep_alive"], "30m")
        self.assertEqual(payload["options"]["num_ctx"], 4096)
        self.assertEqual(payload["options"]["num_gpu"], 0)
        self.assertEqual(payload["options"]["num_thread"], 4)

    async def test_diagnostics_and_length_limit(self):
        body = {"message": {"content": "private reply"}, "done_reason": "length",
                "prompt_eval_count": 50, "eval_count": 100, "eval_duration": 20_000_000_000,
                "load_duration": 1_000_000_000}
        client = OllamaClient("url", "model", InferenceSettings(keep_alive="0"))
        session = Session(Response(body=body))
        with self.assertLogs("ollama_client", level="INFO") as logs:
            result = await client.chat(session, MESSAGES, temperature=0, num_predict=100)
        self.assertIn("length limit", result)
        output = " ".join(logs.output)
        self.assertIn("generation=5.00 tok/s", output)
        self.assertIn("prompt_tokens=50", output)
        self.assertNotIn("private reply", output)
        self.assertEqual(session.requests[0][1]["options"]["temperature"], 0)
        self.assertEqual(session.requests[0][1]["keep_alive"], "0")

    async def test_errors_are_classified_and_slot_released(self):
        client = OllamaClient("url", "model", InferenceSettings())
        for response, kind in [
            (Response(500, {"error": "llama-server process has terminated: signal: killed"}), "memory"),
            (Response(404, {}), "model"),
            (Response(503, {}), "busy"),
            (Response(500, ValueError()), "server"),
            (Response(200, ValueError()), "invalid"),
            (Response(200, {"message": {"thinking": "secret"}}), "empty"),
            (Response(200, {"message": {"content": "<think>unfinished"}}), "empty"),
        ]:
            with self.subTest(kind=kind):
                with self.assertRaises(InferenceError) as error:
                    await client.chat(Session(response), MESSAGES)
                self.assertEqual(error.exception.kind, kind)
        self.assertEqual(await client.chat(Session(Response()), MESSAGES), "Hello")

    async def test_timeout(self):
        client = OllamaClient("url", "model", InferenceSettings(timeout=1))
        with self.assertRaises(InferenceError) as error:
            await client.chat(Session(Response(gate=asyncio.Event())), MESSAGES)
        self.assertEqual(error.exception.kind, "timeout")
        self.assertEqual(await client.chat(Session(Response()), MESSAGES), "Hello")

    async def test_queue_is_bounded_and_serial(self):
        client = OllamaClient("url", "model", InferenceSettings(queue_size=1))
        gate = asyncio.Event()
        session = Session(Response(gate=gate))
        first = asyncio.create_task(client.chat(session, MESSAGES))
        while not session.requests:
            await asyncio.sleep(0)
        second = asyncio.create_task(client.chat(session, MESSAGES))
        await asyncio.sleep(0)
        self.assertEqual(len(session.requests), 1)
        with self.assertRaises(InferenceError) as error:
            await client.chat(session, MESSAGES)
        self.assertEqual(error.exception.kind, "busy")
        gate.set()
        self.assertEqual(await asyncio.gather(first, second), ["Hello", "Hello"])
        self.assertEqual(len(session.requests), 2)

    async def test_queue_wait_timeout(self):
        client = OllamaClient("url", "model", InferenceSettings(queue_timeout=1))
        gate = asyncio.Event()
        session = Session(Response(gate=gate))
        first = asyncio.create_task(client.chat(session, MESSAGES))
        while not session.requests:
            await asyncio.sleep(0)
        with self.assertRaises(InferenceError) as error:
            await client.chat(session, MESSAGES)
        self.assertEqual(error.exception.kind, "busy")
        gate.set()
        await first
        self.assertEqual(await client.chat(Session(Response()), MESSAGES), "Hello")

    async def test_cancellation_releases_capacity(self):
        client = OllamaClient("url", "model", InferenceSettings(queue_size=0))
        session = Session(Response(gate=asyncio.Event()))
        task = asyncio.create_task(client.chat(session, MESSAGES))
        while not session.requests:
            await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(await client.chat(Session(Response()), MESSAGES), "Hello")


