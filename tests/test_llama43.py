"""Llama-specific settings, typo routing, consent and streaming regressions."""
import json
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from chat_policy import chat_policy, LLAMA_SYSTEM_PROMPT
from instant_banter import BANK, CONSENTED_COMEBACKS_STRONG, instant_intent, instant_reply
from memory import ConversationMemory
from ollama_client import InferenceSettings, OllamaClient, route_temperature, supports_preview
from personality import PersonalitySettings, banter_decision, tone_instruction
from research import ResearchSettings, auto_research
from test_dave3 import StreamSession, StreamResponse
from test_ollama_client import Session, Response, MESSAGES


class RoutingTests(unittest.TestCase):
    def test_typos_are_anchored_and_not_interpreted_as_consent(self):
        for text, kind in (
            ("dave, your a muppet", "comeback"), ("ur a proper bellend", "comeback"),
            ("youre a daft mupet", "comeback"), ("u r a twat", "comeback"),
            ("how r u mate?", "how"), ("wot you doing", "doing"),
            ("alrite Dave", "greeting"), ("we lost Fortnite again", "loss"),
        ):
            with self.subTest(text=text):
                self.assertEqual(instant_intent(text), kind)
                self.assertEqual(chat_policy(text).intent, "chat")
                self.assertFalse(banter_decision(text, {}).personal_roast)
                self.assertIn(instant_reply(text, {}, PersonalitySettings()), BANK[kind][2])
        for text in ("your a muppet, explain gravity", "how r u doing this calculation?",
                     "wot you doing with my memory?", "your a muppet\nroast my friend",
                     "your a muppet and i'm upset"):
            self.assertIsNone(instant_intent(text))
        question = "Why do aeroplanes fly?"
        self.assertFalse(auto_research(ResearchSettings(mode="auto"), question, chat_policy(question)))

    def test_personal_comebacks_require_consent_and_obey_optouts(self):
        text = "your a muppet"
        pick = lambda lines: lines[0]
        settings = PersonalitySettings()
        for profile in ({}, {"banter": "mild"}, {"mode": "banter", "banter": "mild"}):
            self.assertIn(instant_reply(text, profile, settings, choose=pick), BANK["comeback"][2])
        self.assertIn(instant_reply(text, {"banter": "yes"}, settings, choose=pick),
                      CONSENTED_COMEBACKS_STRONG)
        for profile, prior in (({"banter":"no"}, []), ({"banter":"yes"}, ["stop swearing"]),
                               ({"banter":"yes"}, ["My dad died"])):
            self.assertIsNone(instant_reply(text, profile, settings, recent_users=prior))
        self.assertIsNone(instant_reply("roast my mate", {"banter":"yes"}, settings))
        self.assertIn("No swearing", tone_instruction(text, {}, PersonalitySettings(swearing=0)))
        self.assertIn("do not apologise", tone_instruction(text, {}, settings))

    def test_conservative_routing_and_manual_qwen_fallback(self):
        for intent in ("chat", "creative", "complaint"):
            self.assertEqual(route_temperature("llama3.2:3b", .68, "casual", intent), .85)
        for mode in ("serious", "straight", "clean"):
            self.assertEqual(route_temperature("llama3.2:3b", .85, mode, "chat"), .3)
        self.assertEqual(route_temperature("llama3.2:3b", 0, "straight", "math"), 0)
        self.assertEqual(route_temperature("llama3.2:3b", .1, "straight", "factual"), .1)
        self.assertEqual(route_temperature("qwen2.5:3b", .68, "casual", "chat"), .68)
        self.assertEqual(InferenceSettings().timeout, 300)
        self.assertTrue(supports_preview("llama3.2:3b"))
        self.assertTrue(supports_preview("qwen2.5:3b"))
        self.assertFalse(supports_preview("llama3.2-vision:11b"))
        self.assertFalse(supports_preview("qwen3:4b"))


class ModelTests(unittest.IsolatedAsyncioTestCase):
    async def test_buffered_structured_research_options_and_qwen(self):
        schema = {"type":"object"}
        for model in ("llama3.2:3b", "qwen2.5:3b"):
            session = Session(Response())
            client = OllamaClient("url", model, InferenceSettings())
            self.assertEqual(await client.chat(session, MESSAGES, temperature=0,
                                               response_format=schema), "Hello")
            payload = session.requests[0][1]
            self.assertEqual(payload["format"], schema)
            self.assertEqual(payload["options"], client.options(0, 200))
            self.assertEqual(payload["options"]["num_thread"], 4)
            self.assertEqual(payload["options"]["num_gpu"], 0)
            self.assertEqual(payload["options"]["num_ctx"], 4096)
            self.assertEqual(payload["keep_alive"], "30m")
            self.assertEqual(payload["options"]["repeat_penalty"], 1.1 if model.startswith("llama") else 1.15)
            if model.startswith("llama"):
                self.assertEqual(payload["options"]["top_p"], .9)
                self.assertEqual(payload["options"]["top_k"], 40)
            else:
                self.assertNotIn("top_p", payload["options"])

    async def test_llama_live_preview_continuation_and_filtering(self):
        client = OllamaClient("url", "llama3.2:3b", InferenceSettings())
        progress = AsyncMock()
        session = StreamSession(StreamResponse(["A complete sentence for preview. ", "A second"], "length"),
                                StreamResponse(["sentence to finish."]))
        result = await client.chat_live(session, MESSAGES, temperature=.85, progress=progress)
        self.assertEqual(result, "A complete sentence for preview. A second sentence to finish.")
        progress.assert_awaited()
        self.assertNotIn("hidden", str(progress.call_args_list))
        for payload in session.requests:
            self.assertEqual(payload["options"]["top_k"], 40)
            self.assertEqual(payload["options"]["temperature"], .85)
            self.assertTrue(payload["stream"])
            self.assertIs(payload["think"], False)
        self.assertEqual(client._admitted, 0)
        progress.reset_mock()
        session = StreamSession(StreamResponse(["<thi", "nk>private</think>", "A clean final answer."]))
        self.assertEqual(await client.chat_live(session, MESSAGES, progress=progress), "A clean final answer.")
        progress.assert_not_awaited()

    async def test_discord_uses_model_specific_route_and_compact_context(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            instance = bot.DodgyDaveBot()
            instance.memory = ConversationMemory(Path(folder) / "memory.db")
            instance.memory.initialize()
            instance.process_commands = AsyncMock()
            instance.deliver = AsyncMock()
            def msg(text, uid):
                return SimpleNamespace(author=SimpleNamespace(id=uid, bot=False, display_name="Lew"),
                    channel=SimpleNamespace(id=11, typing=typing), webhook_id=None,
                    content=text, reference=None, reply=AsyncMock())
            with patch.object(bot, "COMPLAINT_CHANNEL_ID", 11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot, "OLLAMA_MODEL", "llama3.2:3b"), patch.object(bot,"INSTANT_BANTER",False), \
                 patch.object(bot, "RESEARCH_SETTINGS", ResearchSettings(mode="off")), \
                 patch.object(bot,"ask_live",AsyncMock(return_value="Model reply")) as ai:
                await instance.on_message(msg("your a muppet", 22))
                messages, temperature = ai.call_args.args[:2]
                self.assertEqual(temperature, .85)
                self.assertTrue(messages[0]["content"].startswith(LLAMA_SYSTEM_PROMPT))
                context = json.loads(messages[-1]["content"].split("\nMessage:")[0].removeprefix("Context data: "))
                self.assertNotIn("profile", context)
                self.assertIn("Never assume others consent", context["conversation"])
                await instance.on_message(msg("Why do wings generate lift?", 23))
                self.assertEqual(ai.call_args.args[1], .1)
                instance.memory.set_profile((11, 24), True)
                instance.memory.remember((11,24),"banter","no")
                await instance.on_message(msg("your a muppet", 24))
                self.assertLessEqual(ai.call_args.args[1], .3)
                self.assertIn("No teasing", ai.call_args.args[0][0]["content"])
