import unittest
from unittest.mock import patch

from ollama_client import DEFAULT_MODEL, InferenceError, InferenceSettings, OllamaClient
from test_ollama_client import Response, Session


class ResidencySession(Session):
    def __init__(self, models=None, status=200, body=None):
        super().__init__(Response(body={"done": True}))
        self.residency = Response(status, body if body is not None else {"models": models or []})
        self.gets = []

    def get(self, url):
        self.gets.append(url)
        return self.residency


class NemotronQ8(unittest.IsolatedAsyncioTestCase):
    def test_defaults_and_explicit_fallback(self):
        self.assertEqual(DEFAULT_MODEL, "nemotron-3.5-bolt:e2b-q8_0")
        with patch.dict("os.environ", {}, clear=True):
            q8 = InferenceSettings.from_env(DEFAULT_MODEL)
            old = InferenceSettings.from_env("nemotron-3.5-bolt:e2b")
        self.assertEqual((q8.context, q8.threads, q8.keep_alive_api,
                          q8.concurrency, q8.gpu_layers), (4096, 6, -1, 1, 0))
        self.assertEqual((old.context, old.threads), (2048, 4))
        with patch.dict("os.environ", {"OLLAMA_NUM_CTX": "2048",
                                      "OLLAMA_NUM_THREADS": "4",
                                      "OLLAMA_KEEP_ALIVE": "5m"}, clear=True):
            configured = InferenceSettings.from_env(DEFAULT_MODEL)
        self.assertEqual((configured.context, configured.threads,
                          configured.keep_alive_api), (2048, 4, "5m"))

    async def test_restore_after_restart_and_skip_loaded_models(self):
        client = OllamaClient("http://ollama", DEFAULT_MODEL,
                              InferenceSettings(context=4096, threads=6, keep_alive="-1"))
        session = ResidencySession()
        self.assertTrue(await client.restore_if_idle(session))
        self.assertEqual(session.gets, ["http://ollama/api/ps"])
        self.assertEqual(session.requests, [("http://ollama/api/generate", {
            "model": DEFAULT_MODEL, "stream": False, "keep_alive": -1,
            "options": {"num_ctx": 4096, "num_gpu": 0, "num_thread": 6},
        })])
        for model in (DEFAULT_MODEL, "another-model:latest"):
            loaded = ResidencySession([{"name": model}])
            self.assertFalse(await client.restore_if_idle(loaded))
            self.assertFalse(loaded.requests)
        self.assertTrue(await client.restore_if_idle(ResidencySession()))
        self.assertEqual(client._slots._value, 1)

    async def test_no_restore_for_finite_keep_alive_or_active_request(self):
        for keep_alive in ("0", "30m", "-1"):
            client = OllamaClient("http://ollama", DEFAULT_MODEL,
                                  InferenceSettings(keep_alive=keep_alive))
            session = ResidencySession()
            if keep_alive == "-1":
                client._admitted = 1
            self.assertFalse(await client.restore_if_idle(session))
            self.assertFalse(session.gets)
            self.assertFalse(session.requests)

    async def test_invalid_residency_response_releases_slot(self):
        client = OllamaClient("http://ollama", DEFAULT_MODEL,
                              InferenceSettings(keep_alive="-1"))
        for session in (ResidencySession(status=503),
                        ResidencySession(body={"error": "down"}),
                        ResidencySession(body={"models": "invalid"})):
            with self.assertRaises(InferenceError):
                await client.restore_if_idle(session)
            self.assertFalse(session.requests)
            self.assertEqual(client._slots._value, 1)
        self.assertTrue(await client.restore_if_idle(ResidencySession()))
