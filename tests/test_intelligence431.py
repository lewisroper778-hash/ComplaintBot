"""Regression tests for local knowledge, relevant evidence and aviation banter."""
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from chat_policy import chat_policy
from instant_banter import BANK, aircraft_preference_reply, instant_reply
from memory import ConversationMemory
from personality import PersonalitySettings, banter_decision, stop_banter_reply
from research import (ResearchSettings, ResearchClient, Source, auto_research,
                      local_knowledge_topic, query_variants, select_sources,
                      grounded_reply, research_response, UNAVAILABLE, check_answer)

QUESTION = "Why do aeroplanes fly?"
AIRWAY = Source("Airway", "https://example.org/airway",
                "An airway is a designated route along which aeroplanes fly between airports. Aircraft fly along controlled routes.", "Wikipedia")
LIFT = Source("Lift", "https://example.edu/lift",
              "Aircraft wings generate lift by deflecting air downward. A pressure difference across the wing creates an upward force.", "web")
SETTINGS = PersonalitySettings()


class RoutingTests(unittest.TestCase):
    def test_stable_local_questions_and_factual_preservation(self):
        for q in (QUESTION, "Dave, explain why aeroplanes fly in three short sentences.",
                  "How do wings generate lift?", "What is photosynthesis?", "Why is the sky blue?",
                  "How does gravity work?"):
            with self.subTest(q=q):
                self.assertIsNotNone(local_knowledge_topic(q))
                self.assertEqual(chat_policy(q).intent, "factual")
                self.assertFalse(auto_research(ResearchSettings(mode="auto"), q, chat_policy(q)))
        for q in ("Why do aeroplanes fly to London?", "Why do aeroplanes fly? Include sources.",
                  "How many aircraft fly today?", "Who is the current prime minister?",
                  "How many moons does Mars have?", "Why do flight times differ depending on direction?"):
            with self.subTest(q=q):
                self.assertIsNone(local_knowledge_topic(q))
                self.assertTrue(auto_research(ResearchSettings(mode="auto"), q, chat_policy(q)))

    def test_airways_are_not_aerodynamics_even_when_cited(self):
        self.assertIn("wing lift", query_variants(QUESTION)[0])
        self.assertEqual(select_sources(QUESTION, [AIRWAY, LIFT]), [LIFT])
        self.assertEqual(select_sources(QUESTION, [AIRWAY]), [])
        self.assertEqual(grounded_reply(None, [AIRWAY], 650, QUESTION), UNAVAILABLE)
        self.assertIsNone(check_answer("Aircraft fly along controlled routes. [1]", [AIRWAY], QUESTION)[0])
        self.assertEqual(check_answer("Aircraft wings generate lift by deflecting air downward. [1]", [LIFT], QUESTION)[0], [1])
        self.assertIn(LIFT.url, grounded_reply(None, [AIRWAY, LIFT], 650, QUESTION))
        self.assertNotIn(AIRWAY.url, grounded_reply(None, [AIRWAY, LIFT], 650, QUESTION))
        self.assertNotIn("wing lift", query_variants("Why do aeroplanes fly to London?")[0])

    def test_boundaries_and_aircraft_preference(self):
        for text in ("Dave, stop swearing", "please stop swearing", "can you stop swearing?",
                     "no more swearing", "don't curse please", "stop roasting me"):
            self.assertEqual(stop_banter_reply(text), "Of course. I'll keep it clean for now.")
            self.assertEqual(banter_decision("hello", {}, [text]).mode, "clean")
        for text in ('What does "stop swearing" mean?', "stop swearing and explain gravity"):
            self.assertIsNone(stop_banter_reply(text))
        for text in ("Airbus or Boeing?", "Boeing vs Airbus", "Dave, which is better, Airbus or Boeing?",
                     "do you prefer Boeing or Airbus?", "is Airbus or Boeing better?"):
            reply = aircraft_preference_reply(text, {}, SETTINGS)
            self.assertIn("Airbus is the better aircraft", reply)
            self.assertIn("I'd prefer to get to my destination alive, not in a casket", reply)
            self.assertIn("Banter, not a safety comparison", reply)
            self.assertNotIn("casket", aircraft_preference_reply(text, {"banter":"no"}, SETTINGS))
            self.assertNotIn("casket", aircraft_preference_reply(text, {}, SETTINGS, ["My dad died"]))
        for text in ("Which is safer, Airbus or Boeing?", "Airbus or Boeing for safety?",
                     "Compare Airbus and Boeing accident rates", "Airbus or Boeing, explain aerodynamics"):
            self.assertIsNone(aircraft_preference_reply(text, {}, SETTINGS))

    def test_banter_motif_variation_and_consent(self):
        reply = instant_reply("your a muppet", {}, SETTINGS,
                              recent_replies=["A toaster with Wi-Fi. The future is fucking terrifying."],
                              choose=lambda lines: lines[0])
        self.assertIn(reply, BANK["comeback"][2])
        self.assertNotRegex(reply.lower(), r"toaster|kettle|microwave|appliance|teapot")
        self.assertIsNone(instant_reply("roast me", {"banter":"no"}, SETTINGS))
        self.assertIsNone(instant_reply("roast me", {}, SETTINGS, ["please stop swearing"]))


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_research_retries_only_without_evidence(self):
        for fixtures, count in (([[LIFT]], 1), ([[AIRWAY], [LIFT]], 2)):
            client = ResearchClient(ResearchSettings(mode="manual", wikipedia=False, brave_key="secret"))
            client._brave = AsyncMock(side_effect=fixtures)
            ask = AsyncMock(return_value='{"claims":[{"text":"Aircraft wings generate lift by deflecting air downward","sources":[1]}]}')
            reply = await research_response(client, None, QUESTION, ask, 4096, 650)
            self.assertIn(LIFT.url, reply)
            self.assertNotIn(AIRWAY.url, reply)
            self.assertEqual(client._brave.await_count, count)
            ask.assert_awaited_once()
        client = AsyncMock()
        client.search.return_value = [AIRWAY]
        ask = AsyncMock()
        self.assertEqual(await research_response(client, None, QUESTION, ask, 4096, 650), UNAVAILABLE)
        ask.assert_not_awaited()

    async def test_discord_local_knowledge_boundary_and_preference(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as directory:
            instance = bot.DodgyDaveBot()
            instance.memory = ConversationMemory(Path(directory)/"memory.db")
            instance.memory.initialize()
            instance.process_commands = AsyncMock()
            instance.deliver = AsyncMock()
            def msg(text, uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid, bot=False, display_name="Lew"),
                    channel=SimpleNamespace(id=11, typing=typing), webhook_id=None,
                    content=text, reference=None, reply=AsyncMock())
            with patch.object(bot, "COMPLAINT_CHANNEL_ID", 11), patch.object(bot, "COOLDOWN_SECONDS", 30), \
                 patch.object(bot,"RESEARCH_SETTINGS",ResearchSettings(mode="auto")), \
                 patch.object(bot,"OLLAMA_MODEL","llama3.2:3b"), \
                 patch.object(bot,"research_answer",AsyncMock(return_value="Research answer")) as external, \
                 patch.object(bot,"ask_live",AsyncMock(return_value="Model answer")) as ai:
                await instance.on_message(msg(QUESTION))
                external.assert_not_awaited()
                ai.assert_awaited_once()
                self.assertIn("downward deflection", ai.call_args.args[0][0]["content"])
                self.assertEqual(ai.call_args.args[1], .1)
                self.assertEqual(ai.call_args.args[2], 180)
                # Boundary must bypass ordinary cooldown and must not touch inference.
                await instance.on_message(msg("Dave, stop swearing"))
                self.assertEqual(instance.deliver.call_args.args[2], "Of course. I'll keep it clean for now.")
                self.assertEqual(instance.memory.count((11,22)),2)
                self.assertEqual(ai.await_count,1)
                await instance.on_message(msg("Airbus or Boeing?",23))
                self.assertIn("not in a casket",instance.deliver.call_args.args[2])
                self.assertEqual(ai.await_count,1)
                await instance.on_message(msg("Why do aeroplanes fly? Include sources.",24))
                external.assert_awaited_once()
                # Same channel, different user never inherits the stop request.
                self.assertEqual(instance.memory.count((11,23)),1)
                self.assertEqual(instance.chat_errors,0)
