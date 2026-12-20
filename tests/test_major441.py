import random
import unittest
from research import ResearchPresentation, source_followup, wants_source_links
from entertainment import GroupQuiz
from companion import utility
from chat_policy import revision, followup

RESEARCH = "Wind changes ground speed. [1]\n\nSources:\n[1] Wikipedia: <https://en.wikipedia.org/wiki/Wind>"

class PresentationTests(unittest.TestCase):
    def test_source_receipts(self):
        clock = [0]
        p = ResearchPresentation(ttl=10, clock=lambda:clock[0])
        self.assertEqual(p.present((1,2), RESEARCH), "Wind changes ground speed.")
        self.assertIn("https://", p.sources((1,2)))
        self.assertNotIn("https://",p.sources((1,3)))
        self.assertNotIn("https://",p.sources((2,2)))
        self.assertEqual(p.present((1,2), RESEARCH, include_sources=True), RESEARCH)
        clock[0] = 11
        self.assertNotIn("https://",p.sources((1,2)))
        self.assertTrue(wants_source_links("Who owns Airbus? With sources"))
        self.assertFalse(wants_source_links("Who owns Airbus today?"))
        self.assertTrue(source_followup("Dave, where did you get that from?"))
        self.assertFalse(source_followup("What are sources of water?"))

class GroupTests(unittest.TestCase):
    def test_multiplayer_and_scope(self):
        g = GroupQuiz(rng=random.Random(42))
        self.assertIn("Group quiz 1/5",g.respond((1,22),"Lew","Dave start group quiz"))
        self.assertIsNone(g.respond((1,23),"Leo","what is gravity?"))
        correct = g.rounds[1].items[0][2]
        wrong = chr(97+(correct+1)%3)
        self.assertIn("Not quite",g.respond((1,23),"Leo","Dave quiz answer "+wrong))
        self.assertIn("already guessed",g.respond((1,23),"Leo","Dave quiz answer "+chr(97+correct)))
        self.assertIn("Correct",g.respond((1,22),"Lew","Dave quiz answer "+chr(97+correct)))
        self.assertIn("Lew — 1",g.respond((1,23),"Leo","Dave quiz leaderboard"))
        self.assertIn("No group quiz",g.respond((2,22),"Lew","Dave quiz leaderboard"))
        self.assertIn("Only the quiz host",g.respond((1,23),"Leo","Dave quiz stop"))
        self.assertIn("stopped",g.respond((1,22),"Lew","Dave quiz stop"))

class UtilityTests(unittest.TestCase):
    def test_tools_and_followups(self):
        self.assertIn("2h 0m",utility("travel time for 900 nm at 450 knots"))
        self.assertIn("1.852",utility("convert 1 kt to km/h"))
        self.assertIn("100",utility("convert 1 m to cm"))
        self.assertTrue(revision("Can you explain that further?"))
        self.assertTrue(followup("Give me an example of that?"))
        self.assertFalse(followup("Give me an example of photosynthesis"))

class ResearchDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_direct_research_then_links_and_address_filter(self):
        import bot
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from contextlib import asynccontextmanager
        from unittest.mock import AsyncMock, patch
        from research import ResearchSettings
        from memory import ConversationMemory
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            b = bot.DodgyDaveBot()
            b.memory = ConversationMemory(Path(folder)/"test.db")
            b.memory.initialize()
            b.deliver = AsyncMock()
            b.process_commands = AsyncMock()
            def msg(content, user=22):
                return SimpleNamespace(content=content,author=SimpleNamespace(id=user,bot=False,display_name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), patch.object(bot,"ADDRESS_ONLY",True), patch.object(bot,"RESEARCH_SETTINGS",ResearchSettings(mode="auto")), patch.object(bot,"research_answer",AsyncMock(return_value=RESEARCH)) as research:
                await b.on_message(msg("hello everyone"))
                b.deliver.assert_not_awaited()
                await b.on_message(msg("Dave, what causes headwinds?"))
                self.assertEqual(b.deliver.call_args.args[2],"Wind changes ground speed.")
                await b.on_message(msg("Dave, sources?"))
                self.assertIn("https://",b.deliver.call_args.args[2])
                await b.on_message(msg("Dave, sources?",23))
                self.assertNotIn("https://",b.deliver.call_args.args[2])
                research.assert_awaited_once()
