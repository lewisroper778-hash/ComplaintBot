"""Character canon remains independent from user-owned persistent memory."""
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from brain import CANON, DaveIdentity, character_lore_topic
from christmas import CHRISTMAS_MESSAGE
from memory import ConversationMemory
from personality import PersonalitySettings

SETTINGS = PersonalitySettings()


class CharacterCanonTests(unittest.TestCase):
    def test_direct_variants(self):
        d = DaveIdentity()
        for question, fragments in (
            ("Dave, aren't you married to Harry?", ("Harry", "husband")),
            ("Do you remember who you're married to?", ("Harry", "husband")),
            ("What's your husband's name?", ("Harry",)),
            ("Who is Harry?", ("Harry", "husband", "Christmas")),
            ("Are you and Harry still together?", ("Harry", "husband")),
            ("Tell me about your family", CANON.children),
            ("How many kids have you got?", CANON.children),
            ("What did you ask for Christmas?", ("RTX", "gaming PC")),
            ("What did Harry buy you for Christmas?", ("pink", "toy laptop", "alphabet", "mouse")),
            ("What did you ask for and what did he get you for Christmas?", ("RTX", "pink", "alphabet")),
            ("Harry says you went out for milk and forgot to come back for Christmas. What's your take on that?", ("milk",)),
            ("What do you look like?", ("Christmas video",)),
        ):
            with self.subTest(question=question):
                for _ in range(4):
                    answer = d.reply(question, {"name": "Harry", "favourite_colour": "blue"}, SETTINGS)
                    self.assertTrue(answer, question)
                    for fragment in fragments:
                        self.assertIn(fragment.casefold(), answer.casefold())

    def test_canon_boundaries_and_contextual_gift(self):
        d = DaveIdentity()
        for question in ("Who is my husband?", "What did Harry buy Tom?",
                         "Who is your husband and calculate 2+2?", "What did he get you?"):
            self.assertIsNone(character_lore_topic(question))
            self.assertIsNone(d.reply(question, {}, SETTINGS))
        self.assertIn("toy laptop", d.reply("What did he get you?", {}, SETTINGS,
                      ["What did you ask for Christmas?"]))
        self.assertIsNone(d.reply("What did he get you?", {}, SETTINGS, ["My friend is Tom"]))
        self.assertIn("AI", d.reply("Are you human?", {}, SETTINGS))
        for fact in (CANON.husband, *CANON.children, CANON.gift_wanted, CANON.gift_received):
            self.assertIn(fact, d.instruction())
        for fact in (CANON.husband, *CANON.children):
            self.assertIn(fact, CHRISTMAS_MESSAGE)
        for question in ("Are you still married?", "What did Harry get you?", "Tell me about your family"):
            self.assertIn("fictional" if "married" in question or "family" in question else "Christmas story",
                          d.reply(question, {"banter": "no"}, SETTINGS))
        first = d.lore_reply("spouse", "Are you married?", {}, SETTINGS)
        second = d.lore_reply("spouse", "Are you married?", {}, SETTINGS, prior_answers=[first])
        self.assertNotEqual(first, second)


class DiscordCanonTests(unittest.IsolatedAsyncioTestCase):
    async def test_restart_and_user_memory_isolation(self):
        import bot

        @asynccontextmanager
        async def typing():
            yield

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.db"
            key, other = (11, 22), (11, 23)
            mem = ConversationMemory(path, automatic=True)
            mem.initialize()
            mem.set_profile(key, True)
            mem.remember(key, "favourite_colour", "blue")
            mem.remember(key, "name", "Harry")
            mem.set_profile(other, False)

            def instance():
                b = bot.DodgyDaveBot()
                b.memory = ConversationMemory(path, automatic=True)
                b.memory.initialize()
                b.deliver = AsyncMock()
                b.process_commands = AsyncMock()
                b.cloud_answer_for_message = AsyncMock()
                return b

            def msg(content, uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,name="tester",display_name="Harry"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,content=content,reply=AsyncMock())

            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"IDENTITY",DaveIdentity()), patch.object(bot,"ask_live",AsyncMock()) as ai, \
                 patch.object(bot,"research_answer",AsyncMock()) as research:
                b = instance()
                await b.on_message(msg("Dave, aren't you married to Harry?"))
                self.assertIn("Harry", b.deliver.call_args.args[2])
                await b.on_message(msg("What did you ask for Christmas?"))
                self.assertIn("RTX", b.deliver.call_args.args[2])
                b = instance()  # Simulate restart, same durable personal database.
                await b.on_message(msg("What did Harry get you for Christmas?", 23))
                self.assertIn("toy laptop", b.deliver.call_args.args[2].lower())
                await b.on_message(msg("Are you and Harry still together?", 23))
                self.assertIn("Harry", b.deliver.call_args.args[2])
                await b.on_message(msg("What's my favourite colour?"))
                self.assertIn("blue", b.deliver.call_args.args[2])
                self.assertEqual(b.memory.facts(key), {"favourite_colour": "blue", "name": "Harry"})
                self.assertEqual(b.memory.facts(other), {})
                self.assertTrue(b.memory.opted_out(other))
                ai.assert_not_awaited()
                research.assert_not_awaited()
                b.cloud_answer_for_message.assert_not_awaited()
