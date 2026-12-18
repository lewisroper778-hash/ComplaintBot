"""Fast banter regressions, including Discord routing without Ollama."""
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from chat_policy import chat_policy
from instant_banter import BANK, instant_intent, instant_reply
from memory import ConversationMemory
from personality import PersonalitySettings, banter_decision, self_roast_requested, tone_instruction
from research import ResearchSettings, auto_research

SETTINGS = PersonalitySettings()


class InstantTests(unittest.TestCase):
    def test_examples_are_short_and_sweary(self):
        cases = {
            "Alright Dave, you dodgy bastard!": "greeting",
            "hello cunt": "greeting",
            "How are you?": "how",
            "What are you doing?": "doing",
            "You're about as useful as a chocolate teapot.": "comeback",
            "You're a fucking toaster": "comeback",
            "I've lost ten games of Fortnite in a row.": "loss",
            "We came second in Fortnite again.": "loss",
            "we lost again": "loss",
            "I finally won a game": "win",
            "I'm going to bed.": "bye",
            "Cheers Dave": "thanks",
            "Dave, tell us a secret": "secret",
            "Are you intelligent?": "smart",
            "Roast me, don't hold back.": "roast",
        }
        for text, kind in cases.items():
            with self.subTest(text=text):
                self.assertEqual(instant_intent(text), kind)
                self.assertEqual(chat_policy(text).intent, "chat")
                reply=instant_reply(text, {}, SETTINGS, choose=lambda lines:lines[0])
                self.assertIsNotNone(reply)
                self.assertLess(len(reply), 160)
                self.assertRegex(reply.lower(),r"fuck|shit|bollocks|bloody|bastard")

    def test_mixed_and_factual_requests_do_not_get_canned_reply(self):
        for text in ("Hello, explain why aeroplanes fly", "You're a toaster, how does radar work?",
                     "What are you doing to improve memory?", "we lost ten games, help me improve",
                     "roast my friend", "roast @everyone", "roast me and my mate",
                     "I'm bored", "give us a quiz", "tell us a funny story",
                     "hello\nwhat is my name?", "I lost my dad", "what is a chocolate teapot?"):
            self.assertIsNone(instant_reply(text, {}, SETTINGS), text)
        q="Why do flight times differ depending on direction?"
        self.assertTrue(auto_research(ResearchSettings(mode="auto"), q, chat_policy(q)))

    def test_profanity_tier_and_explicit_level_overrides(self):
        for kind, tiers in BANK.items():
            for line in tiers[0]:
                self.assertNotRegex(line.lower(),r"\b(?:fuck\w*|shit\w*|bollocks|bloody|bastard|wanker|cunt)\b")
            for line in tiers[1]:
                self.assertNotRegex(line.lower(),r"\b(?:fuck\w*|shit\w*|cunt|wanker)\b")
        for limits in (PersonalitySettings(20,100,100,85), PersonalitySettings(100,0,100,85),
                       PersonalitySettings(100,100,100,10)):
            self.assertIsNone(instant_reply("hello",{},limits))
        self.assertIn(instant_reply("hello",{},PersonalitySettings(100,100,0,85)),BANK["greeting"][0])
        self.assertIn(instant_reply("hello",{},PersonalitySettings(100,100,65,85)),BANK["greeting"][1])

    def test_optout_and_serious_context(self):
        for profile in ({"banter":"no"}, {"mode":"supportive"}, {"mode":"technical"}, {"mode":"banter","banter":"no"}):
            self.assertIsNone(instant_reply("roast me",profile,SETTINGS))
            self.assertIsNone(instant_reply("hello",profile,SETTINGS))
        for prior in (["My dad died"], ["I'm in pain"], ["stop swearing"], ["that hurt"]):
            self.assertIsNone(instant_reply("hello",{},SETTINGS,recent_users=prior))
        self.assertEqual(banter_decision("roast me",{"banter":"yes"},["stop swearing"]).mode,"clean")
        self.assertIn("No teasing",tone_instruction("hello",{},SETTINGS,["stop swearing"]))
        self.assertIsNone(instant_reply("hello",{},SETTINGS,intent="factual"))

    def test_consent_scope(self):
        self.assertTrue(self_roast_requested("roast me, don’t hold back"))
        self.assertIn(instant_reply("roast me",{},SETTINGS),BANK["roast"][2])
        self.assertFalse(banter_decision("you're a toaster",{}).personal_roast)
        self.assertIn(instant_reply("you're a toaster",{},SETTINGS),BANK["comeback"][2])
        self.assertIsNone(instant_reply("roast everyone",{"banter":"yes"},SETTINGS))
        self.assertIsNone(instant_reply("mock my landing",{"banter":"yes"},SETTINGS))

    def test_recent_lines_are_not_reused_and_exhaustion_falls_through(self):
        replies=[]
        for _ in BANK["greeting"][2]:
            reply=instant_reply("hello",{},SETTINGS,recent_replies=replies,choose=lambda lines:lines[0])
            self.assertNotIn(reply,replies)
            replies.append(reply)
        self.assertIsNone(instant_reply("hello",{},SETTINGS,recent_replies=replies))
        self.assertNotEqual(instant_reply("hello",{},SETTINGS,recent_replies=[replies[0].upper()],choose=lambda lines:lines[0]),replies[0])


class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_fast_path_and_fallback_keep_existing_discord_delivery_memory(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            instance=bot.DodgyDaveBot()
            instance.memory=ConversationMemory(Path(folder)/"memory.db")
            instance.memory.initialize()
            instance.process_commands=AsyncMock()
            instance.deliver=AsyncMock()
            def msg(text, uid=22, reference=None):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,display_name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,content=text,
                    reference=reference,reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"INSTANT_BANTER",True), patch.object(bot,"PERSONALITY",SETTINGS), \
                 patch.object(bot,"ask_live",AsyncMock(return_value="Model reply")) as ai:
                await instance.on_message(msg("Alright Dave, you dodgy bastard!"))
                first=instance.deliver.call_args.args[2]
                self.assertIn(first,BANK["greeting"][2])
                await instance.on_message(msg("hello"))
                self.assertNotEqual(instance.deliver.call_args.args[2],first)
                await instance.on_message(msg("give us a quiz"))
                self.assertIn("Question 1/3",instance.deliver.call_args.args[2])
                await instance.on_message(msg("2+2"))
                self.assertIn("4",instance.deliver.call_args.args[2])
                ai.assert_not_awaited()
                self.assertEqual(instance.memory.count((11,22)),4)
                # Another member with opt-out gets the model and cannot affect the first member.
                instance.memory.set_profile((11,23),True)
                instance.memory.remember((11,23),"banter","no")
                await instance.on_message(msg("hello",23))
                self.assertIn("No teasing",ai.call_args.args[0][0]["content"])
                # Serious context and an unowned reply reference must fall through.
                instance.memory.append((11,24),"My dad died","Sorry to hear that")
                await instance.on_message(msg("hello",24))
                self.assertIn("No sarcasm",ai.call_args.args[0][0]["content"])
                await instance.on_message(msg("you're a toaster",25,SimpleNamespace(resolved=None)))
                self.assertEqual(instance.deliver.call_args.args[2],"Model reply")
                with patch.object(bot,"INSTANT_BANTER",False):
                    await instance.on_message(msg("hello",26))
                    self.assertEqual(instance.deliver.call_args.args[2],"Model reply")
                self.assertEqual(ai.await_count,4)
                self.assertEqual(instance.chat_errors,0)
