"""Dual-model regression tests without a live Ollama or Discord token."""
import asyncio
import unittest
from unittest.mock import patch, AsyncMock
from ollama_client import OllamaClient, InferenceSettings, InferenceError
from test_ollama_client import Response, Session, MESSAGES

PRIMARY = "qwen3.5:2b"
DEEP = "nemotron-3.5-bolt:e2b"

class ModelsSession(Session):
    def __init__(self, models=(), evict=False):
        super().__init__(Response(body={"done": True}))
        self.models = set(models)
        self.evict = evict
    def post(self, url, json):
        if self.evict:
            self.models.clear()
        self.models.add(json["model"])
        return super().post(url, json)
    def get(self, url):
        return Response(body={"models": [{"name": m} for m in self.models]})

class DualTests(unittest.IsolatedAsyncioTestCase):
    def client(self):
        return OllamaClient("http://ollama", PRIMARY, InferenceSettings(keep_alive="-1"), deep_model=DEEP)

    async def test_preload_both_and_no_reload(self):
        ai, session = self.client(), ModelsSession()
        kw = dict(headroom=lambda: 8192, minimums={PRIMARY: 4096, DEEP: 5632})
        self.assertTrue(await ai.restore_residents(session, **kw))
        self.assertEqual([req[1]["model"] for req in session.requests], [DEEP, PRIMARY])
        self.assertTrue(all(req[1]["keep_alive"] == -1 for req in session.requests))
        self.assertTrue(await ai.restore_residents(session, **kw))
        self.assertEqual(len(session.requests), 2)

    async def test_headroom_and_unexpected_model_guard(self):
        ai, session = self.client(), ModelsSession([DEEP])
        kw = dict(headroom=lambda: 1000, minimums={PRIMARY: 4096, DEEP: 5632})
        self.assertFalse(await ai.restore_residents(session, **kw))
        self.assertFalse(session.requests)
        session.models.add("other:latest")
        self.assertFalse(await ai.restore_residents(session, headroom=lambda: 9000, minimums={}))
        self.assertFalse(session.requests)

    async def test_eviction_blocks_preload_loop(self):
        ai, session = self.client(), ModelsSession([DEEP], evict=True)
        kw = dict(headroom=lambda: 8192, minimums={PRIMARY: 4096, DEEP: 5632})
        self.assertFalse(await ai.restore_residents(session, **kw))
        self.assertFalse(await ai.restore_residents(session, **kw))
        self.assertEqual(len(session.requests), 1)
        self.assertIn("eviction", ai.residency)
        self.assertEqual(ai._slots._value, 1)

    async def test_chat_and_vision_use_models_and_keep_alive(self):
        ai = self.client()
        session = Session(Response())
        self.assertEqual(await ai.chat(session, MESSAGES), "Hello")
        self.assertEqual(await ai.chat(session, MESSAGES, model=DEEP), "Hello")
        self.assertEqual(await ai.describe_image(session, PRIMARY, "encoded", "What colour?"), "Hello")
        self.assertEqual(await ai.describe_image(session, "nonresident:latest", "encoded", "What colour?"), "Hello")
        payloads = [p for _, p in session.requests]
        self.assertEqual([p["model"] for p in payloads], [PRIMARY, DEEP, PRIMARY, "nonresident:latest"])
        self.assertEqual([p["keep_alive"] for p in payloads], [-1, -1, -1, 0])
        self.assertEqual(payloads[2]["messages"][1]["images"], ["encoded"])
        self.assertIs(payloads[2]["think"], False)
        self.assertEqual(ai.model, PRIMARY)

    async def test_shared_gate(self):
        ai = self.client()
        gate = asyncio.Event()
        session = Session(Response(gate=gate))
        task = asyncio.create_task(ai.chat(session, MESSAGES, model=DEEP))
        await asyncio.sleep(.01)
        vision = asyncio.create_task(ai.describe_image(session, PRIMARY, "encoded", "What colour?"))
        await asyncio.sleep(.01)
        self.assertEqual(len(session.requests), 1)
        gate.set()
        await asyncio.gather(task, vision)
        self.assertEqual(len(session.requests), 2)
        self.assertEqual(ai._admitted, 0)

    def test_chat_routing(self):
        import bot
        with patch.object(bot, "OLLAMA_MODEL", PRIMARY), patch.object(bot, "DEEP_MODEL", DEEP):
            self.assertEqual(bot.selected_text_model("That's great", "chat"), PRIMARY)
            self.assertEqual(bot.selected_text_model("Deep think about this", "chat"), DEEP)
            self.assertEqual(bot.selected_text_model("Write a Python script", "technical"), DEEP)
            self.assertEqual(bot.selected_text_model("Try again", "chat", True), DEEP)

    async def test_discord_message_routes_and_history(self):
        import bot
        from contextlib import asynccontextmanager
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from memory import ConversationMemory
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            instance = bot.DodgyDaveBot()
            instance.memory = ConversationMemory(Path(folder)/"memory.db", automatic=True)
            instance.memory.initialize()
            instance.memory.set_profile((11,22), True)
            instance.deliver = AsyncMock()
            instance.process_commands = AsyncMock()
            instance.cloud.enabled = False
            def msg(q):
                return SimpleNamespace(content=q, author=SimpleNamespace(id=22, bot=False, display_name="Lew", name="Lew"),
                    channel=SimpleNamespace(id=11, typing=typing), webhook_id=None, reference=None,
                    attachments=[], reply=AsyncMock())
            with patch.object(bot, "COMPLAINT_CHANNEL_ID", 11), patch.object(bot, "COOLDOWN_SECONDS", 0), \
                    patch.object(bot, "ADDRESS_ONLY", False), patch.object(bot, "INSTANT_BANTER", False), \
                    patch.object(bot, "OLLAMA_MODEL", PRIMARY), patch.object(bot, "DEEP_MODEL", DEEP), \
                    patch.object(bot, "ask_live", AsyncMock(return_value="An excellent suggestion.")) as ask:
                await instance.on_message(msg("Dave, invent a slogan for a fictional library"))
                self.assertIn(PRIMARY, instance.monitor.last_answer((11,22)))
                ask.reset_mock()
                await instance.on_message(msg("Dave, deep think: compare two database indexing strategies for a write-heavy workload"))
                ask.assert_awaited_once()
                self.assertEqual(ask.call_args.kwargs.get("model"), DEEP)
                self.assertIn(DEEP, instance.monitor.last_answer((11,22)))
                self.assertIn("An excellent suggestion.", str(instance.memory.recent((11,22), 6)))
