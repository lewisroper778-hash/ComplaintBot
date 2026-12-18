"""Regression tests for the 4.1 tone policy and routing."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from chat_policy import chat_policy
from companion import companion_instruction
from memory import ConversationMemory
from personality import (PersonalitySettings, banter_decision, tone_instruction,
                         relevant_running_joke)
from research import ResearchSettings, auto_research


class BanterTests(unittest.TestCase):
    def setUp(self):
        self.settings = PersonalitySettings()

    def test_ordinary_chat_invites_banter_without_keywords(self):
        for message in ("I'm back", "I lost ten games in a row", "How are you?"):
            tone = tone_instruction(message, {}, self.settings)
            self.assertIn("spontaneous dry sarcasm", tone)
            self.assertIn("fuck", tone)
            self.assertIn("not a person", tone)
        self.assertIn("natural British profanity", tone_instruction(
            "I'm back", {}, PersonalitySettings(80,85,65,90)))

    def test_swearing_is_configurable(self):
        tone = tone_instruction("roast me", {"banter": "yes"},
                                PersonalitySettings(0,0,0,0))
        self.assertIn("No swearing", tone)
        self.assertIn("Keep sarcasm minimal", tone)
        self.assertNotIn("Fucking hell", tone)

    def test_consent_and_third_party(self):
        self.assertTrue(banter_decision("roast me!", {}).personal_roast)
        self.assertTrue(banter_decision("I lost again", {"banter":"yes"}).personal_roast)
        self.assertTrue(banter_decision("hiya", {"mode":"banter"}).personal_roast)
        self.assertFalse(banter_decision("hiya", {"mode":"banter","banter":"mild"}).personal_roast)
        for text in ("you're a fucking toaster", "roast my friend", "roast @Tom", "roast everyone"):
            self.assertFalse(banter_decision(text, {}).personal_roast)
        self.assertFalse(banter_decision("roast Tom", {"banter":"yes"}).personal_roast)
        self.assertFalse(banter_decision("roast me", {"banter":"yes"}, intent="complaint").personal_roast)
        self.assertIn("Never target another member", tone_instruction("our squad lost", {}, self.settings))

    def test_opt_out_and_serious_override_consent(self):
        for profile in ({"banter":"no","mode":"banter"}, {"mode":"supportive","banter":"yes"}):
            self.assertEqual(banter_decision("roast me",profile).mode,"clean")
            self.assertIn("No teasing",tone_instruction("roast me",profile,self.settings))
        self.assertEqual(banter_decision("stop swearing",{"banter":"yes"}).mode,"clean")
        self.assertEqual(banter_decision("that hurt",{"banter":"yes"}).mode,"clean")
        for text, recent in (("I feel hopeless", []), ("yeah", ["My dad died"]),
                             ("I'm struggling", []), ("roast me", ["I had a shit day"])):
            profile={"banter":"yes","mode":"banter"}
            self.assertEqual(banter_decision(text,profile,recent).mode,"serious")
            self.assertIn("No sarcasm",tone_instruction(text,profile,self.settings,recent))
            self.assertIn("no jokes",companion_instruction(text,profile,recent))

    def test_facts_and_math_still_have_priority(self):
        for message, intent in [("Why do aeroplanes fly?", "factual"),
                                ("What is 10% of 80?", "math"),
                                ("How does a bloody jet engine work?", "factual")]:
            policy=chat_policy(message)
            self.assertEqual(policy.intent,intent)
            self.assertLessEqual(policy.temperature,0.1)
            self.assertEqual(banter_decision(message,{"banter":"yes"},intent=intent).mode,"straight")
        self.assertEqual(banter_decision("hey",{"mode":"technical"}).mode,"straight")

    def test_social_routing_no_external_search(self):
        settings = ResearchSettings(mode="auto")
        for text in ("How are you?", "hello cunt", "you're a fucking toaster",
                     "Dave, roast me!", "give me a comeback", "what's up mate"):
            with self.subTest(text=text):
                policy=chat_policy(text)
                self.assertEqual(policy.intent,"chat")
                self.assertFalse(auto_research(settings,text,policy))
                self.assertLessEqual(policy.num_predict,150)
        q="Why do flight times differ depending on direction?"
        self.assertTrue(auto_research(settings,q,chat_policy(q)))

    def test_running_joke_relevance_and_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            db=ConversationMemory(Path(folder)/"test.db")
            db.initialize()
            key=(1,2)
            db.set_profile(key,True)
            db.remember(key,"running_joke","toaster brigade")
            profile=db.facts(key)
            decision=banter_decision("toaster again",profile)
            self.assertTrue(relevant_running_joke("toaster again",profile,decision))
            self.assertFalse(relevant_running_joke("what's for dinner",profile,decision))
            self.assertFalse(relevant_running_joke("toaster",profile,banter_decision("toaster",{"banter":"no"})))
            self.assertFalse(relevant_running_joke("toaster",db.facts((1,3)),decision))
            self.assertFalse(relevant_running_joke("toaster",db.facts((3,2)),decision))

    def test_companion_does_not_conflict_with_casual_prompt(self):
        text="I lost ten games"
        self.assertIn("light joke about the situation",companion_instruction(text,{},[]))
        self.assertIn("no teasing",companion_instruction(text,{"banter":"no"},[]))


class ComplaintIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_complaint_uses_same_speaker_opt_out_and_recent_serious_context(self):
        import bot
        with tempfile.TemporaryDirectory() as folder:
            db=ConversationMemory(Path(folder)/"test.db")
            db.initialize()
            db.set_profile((11,22),True)
            db.remember((11,22),"banter","no")
            db.append((11,44),"My dad died","Sorry to hear that")
            with patch.object(bot.bot,"memory",db), patch.object(bot.bot,"cooldowns",{}), \
                 patch.object(bot,"COMPLAINT_CHANNEL_ID",0), patch.object(bot,"ask_ollama",AsyncMock(return_value="Reply")) as ask:
                for uid, expected in ((22,"No teasing"),(33,"Roast the situation"),(44,"No sarcasm")):
                    interaction=SimpleNamespace(channel_id=11,user=SimpleNamespace(id=uid),
                        response=SimpleNamespace(defer=AsyncMock(),send_message=AsyncMock()),
                        followup=SimpleNamespace(send=AsyncMock()))
                    await bot.complaint.callback(interaction,"My coffee is cold")
                    prompt=ask.call_args.args[0][0]["content"]
                    self.assertIn(expected,prompt)
                    interaction.followup.send.assert_awaited_once()
