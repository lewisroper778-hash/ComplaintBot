import unittest
from unittest.mock import patch

from ollama_client import InferenceSettings, OllamaClient, compact_prompt_model, supports_preview
from test_ollama_client import Session, Response


class NemotronTests(unittest.IsolatedAsyncioTestCase):
    def test_profile_defaults_and_overrides(self):
        with patch.dict("os.environ", {}, clear=True):
            settings = InferenceSettings.from_env("nemotron-3.5-bolt:e2b")
            self.assertEqual((settings.context, settings.keep_alive, settings.threads, settings.gpu_layers), (2048, "-1", 4, 0))
            self.assertEqual(InferenceSettings.from_env("llama3.2:3b").keep_alive, "30m")
        with patch.dict("os.environ", {"OLLAMA_KEEP_ALIVE": "5m", "OLLAMA_NUM_CTX":"3072"}):
            settings = InferenceSettings.from_env("nemotron-3.5-bolt:e2b")
            self.assertEqual((settings.context, settings.keep_alive), (3072, "5m"))
        self.assertTrue(compact_prompt_model("nemotron-3.5-bolt:e2b"))
        self.assertFalse(supports_preview("nemotron-3.5-bolt:e2b"))

    async def test_preload_payload(self):
        client = OllamaClient("http://ollama", "nemotron-3.5-bolt:e2b", InferenceSettings(context=2048, keep_alive="-1"))
        session = Session(Response(body={"done": True, "response": ""}))
        await client.preload(session)
        url, payload = session.requests[0]
        self.assertEqual(url, "http://ollama/api/generate")
        self.assertEqual(payload, {"model": "nemotron-3.5-bolt:e2b", "keep_alive": -1, "stream": False,
                                   "options": {"num_ctx":2048, "num_gpu":0, "num_thread":4}})
        self.assertEqual(client._slots._value, 1)

    async def test_numeric_keep_alive_chat_payload(self):
        messages = [{"role": "system", "content": "Dave"}, {"role": "user", "content": "Hi"}]
        for raw, expected in (("-1", -1), ("-1m", "-1m"), ("0", 0), ("30m", "30m"), ("60", 60)):
            client = OllamaClient("http://ollama", "nemotron-3.5-bolt:e2b", InferenceSettings(keep_alive=raw))
            session = Session(Response())
            await client.chat(session, messages)
            self.assertEqual(session.requests[0][1]["keep_alive"], expected)
            self.assertEqual(client.settings.indefinite, raw.startswith("-"))
