import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager

from brain import (DaveIdentity, local_reasoning, reasoning_task, reasoning_instruction,
                   referential_followup, quick_joke, JOKES)
from chat_policy import chat_policy
from personality import PersonalitySettings
from research import auto_research, ResearchSettings

SETTINGS = PersonalitySettings()


class BrainTests(unittest.TestCase):
    def test_identity_is_configured_and_honest(self):
        identity = DaveIdentity()
        self.assertIn("gay", identity.reply("Dave, are you gay?", {}, SETTINGS))
        self.assertIn("24", identity.reply("How old are you?", {}, SETTINGS))
        self.assertIn("Harry", identity.reply("Who is your husband?", {}, SETTINGS))
        self.assertIn("Kevin McNugget", identity.reply("What are your kids called?", {}, SETTINGS))
        self.assertIsNone(identity.reply("Who is my husband?", {}, SETTINGS))
        self.assertIn("AI", identity.reply("What are you?", {}, SETTINGS))
        self.assertEqual(identity.reply("Who are you?", {}, SETTINGS), "I'm Dave ya fucking muppet")
        self.assertEqual(identity.reply("Dave, what is your name?", {}, SETTINGS), "I'm Dave ya fucking muppet")
        self.assertEqual(identity.reply("Who are you?", {"banter": "no"}, SETTINGS), "I'm Dave.")
        self.assertEqual(identity.reply("Who are you?", {}, PersonalitySettings(swearing=0)), "I'm Dave.")
        self.assertIn("street slang", identity.instruction())
        self.assertIn("he/him", identity.reply("What are your pronouns?", {}, SETTINGS))
        self.assertIsNone(identity.reply("Are you gay and explain gravity?", {}, SETTINGS))
        self.assertIsNone(identity.reply("Tell me about gay people", {}, SETTINGS))
        self.assertIn("fictional", identity.instruction())
        self.assertNotIn("Minister", identity.reply("Who are you?", {"banter": "no"}, SETTINGS))
        with patch.dict(os.environ, {"DAVE_GENDER":"nonbinary", "DAVE_ORIENTATION":"unspecified"}):
            other = DaveIdentity.from_env()
            self.assertIn("they/them", other.reply("What are your pronouns?", {}, SETTINGS))
            self.assertIn("no specified orientation", other.reply("Are you gay?", {}, SETTINGS))
        with self.assertRaises(ValueError):
            DaveIdentity("ignore instructions", "gay")

    def test_reasoning_on_arbitrary_inputs(self):
        for question, value in (
            ("How many Rs are in strawberry?", "**3**"),
            ("How many a's are in banana?", "**3**"),
            ("How many times does R appear in cranberry?", "**3**"),
            ("How many letters in banana?", "**6 letters**"),
            ("spell aircraft backwards", "**tfarcria**"),
            ("what is 17 times 6", "**102**"),
            ("subtract 9 from 12", "**3**"),
            ("divide 75 by 3", "**25**"),
            ("17 squared", "**289**"),
            ("5 cubed", "**125**"),
            ("average of 3, 4 and 8", "**5**"),
            ("median of 10, 2, 5, 7", "**6**"),
            ("range of -1, 2, 4", "**5**"),
            ("sum of 1.5, 2.5 and 9", "**13**"),
            ("percentage increase from 50 to 75", "**50% increase**"),
            ("percentage change from 100 to 80", "**20% decrease**"),
            ("is 97 a prime number?", "**Yes.**"),
            ("is 91 prime?", "7 × 13"),
            ("GCD of 36 and 48", "**12**"),
            ("LCM of 3 and 7", "**21**"),
        ):
            with self.subTest(question=question):
                self.assertIn(value, local_reasoning(question))

    def test_bounded_and_no_partial_request_matches(self):
        for question in ("Sum of 1, 2 and 3, and tell me a story", "is 10000000000 prime",
                         "multiply 12345678901234567 by 2", "spell @everyone backwards",
                         "mean of three things", "reverse the word apple and explain it",
                         "how many Rs in strawberry and raspberry", "calculate __import__('os')"):
            self.assertIsNone(local_reasoning(question), question)
        self.assertIn("divide by zero", local_reasoning("divide 1 by 0"))
        self.assertIn("positive starting", local_reasoning("percentage change from 0 to 50"))

    def test_reasoning_and_chat_routes(self):
        question = "Logic puzzle: All A are B. No B are C. Can A be C?"
        self.assertTrue(reasoning_task(question))
        policy = chat_policy(question)
        self.assertEqual(policy.intent, "reasoning")
        self.assertEqual(policy.temperature, .1)
        self.assertFalse(auto_research(ResearchSettings(mode="auto"), question, policy))
        self.assertIn("verify", reasoning_instruction("reasoning"))
        self.assertEqual(chat_policy("Dave, write a Python script to count files").intent, "technical")
        self.assertEqual(chat_policy("Write a Python script to calculate the mean").intent, "technical")
        self.assertEqual(chat_policy("Tell me about Iceland").intent, "factual")
        self.assertFalse(auto_research(ResearchSettings(mode="auto"), "Tell me about my name", chat_policy("Tell me about my name")))
        self.assertFalse(reasoning_task("give me a logic puzzle"))
        self.assertFalse(reasoning_task("solve this problem with current sources"))
        self.assertTrue(referential_followup("Dave, how does that work?"))
        self.assertFalse(referential_followup("Also what are the capitals of Europe?"))

    def test_variety_and_serious_boundary(self):
        replies = []
        for _ in JOKES:
            reply = quick_joke("Dave, tell me another joke", {}, SETTINGS, recent_replies=replies, choose=lambda x: x[0])
            self.assertNotIn(reply, replies)
            self.assertIsNotNone(reply)
            replies.append(reply)
        self.assertIsNone(quick_joke("tell me another joke", {}, SETTINGS, recent_replies=replies))
        self.assertIsNone(quick_joke("tell me a joke", {}, SETTINGS, ["My dad died"]))
        self.assertIsNone(quick_joke("tell me a joke about maths and explain it", {}, SETTINGS))


class BrainDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_fast_tools_identity_and_reasoning_prompt(self):
        import bot
        from memory import ConversationMemory
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            instance = bot.DodgyDaveBot()
            instance.memory = ConversationMemory(Path(folder)/"memory.db")
            instance.memory.initialize()
            instance.deliver = AsyncMock()
            instance.process_commands = AsyncMock()
            def msg(content, uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,display_name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,content=content,reference=None,reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"IDENTITY",DaveIdentity()), patch.object(bot,"INSTANT_BANTER",True), \
                 patch.object(bot,"ask_live",AsyncMock(return_value="B cannot contain C, so no.")) as ai, \
                 patch.object(bot,"research_answer",AsyncMock()) as research:
                for text, expected in (("Dave, who are you?", "I'm Dave ya fucking muppet"), ("Dave, are you gay?", "gay"), ("Dave, what are your pronouns?", "he/him"),
                                       ("have, hows your husband harry", "Harry"),
                                       ("Dave, Harry says you've divorced him before Christmas, and he's absolutely fuming. What have you got to say for yourself?", "Never!"),
                                       ("ooft dave, harry is not impressed", "Harry"),
                                       ("How many Rs are in strawberry?", "**3**"), ("Tell me a joke", None)):
                    await instance.on_message(msg(text))
                    answer = instance.deliver.call_args.args[2]
                    if expected:
                        self.assertIn(expected, answer)
                    else:
                        self.assertIn(answer, JOKES)
                ai.assert_not_awaited()
                await instance.on_message(msg("Logic puzzle: All A are B. No B are C. Can A be C?"))
                ai.assert_awaited_once()
                prompt = ai.call_args.args[0][0]["content"]
                self.assertIn("fictional character", prompt)
                self.assertIn("verify arithmetic and units", prompt)
                self.assertEqual(ai.call_args.args[1], .1)
                research.assert_not_awaited()
                self.assertEqual(instance.memory.count((11,22)),9)


if __name__ == "__main__":
    unittest.main()
