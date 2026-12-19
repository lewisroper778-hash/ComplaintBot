import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from chat_policy import chat_policy
from entertainment import ConversationGames, game_request
from memory import ConversationMemory
from personality import PersonalitySettings


class PartyGamesTests(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.games = ConversationGames(capacity=2, ttl=60, rng=random.Random(19), clock=lambda: self.now)
        self.settings = PersonalitySettings(sarcasm=100, swearing=100)
        self.key = (1, 2)

    def play(self, text, key=None, profile=None, recent=()):
        return self.games.respond(key or self.key, text, profile or {}, self.settings, recent)

    def assert_names(self, reply, names):
        self.assertIsNotNone(reply)
        lines = reply.splitlines()[1:]
        self.assertEqual(len(lines), 3)
        self.assertEqual({line.split("**")[1] for line in lines}, set(names))
        self.assertIn("Eliminate (game only)", reply)

    def test_screenshot_and_cross_user_followup(self):
        question = "Hey Dave, Kiss, Marry, Kill\n\nWith Boris Johnson, Danny Devito and David Cameron"
        names = ("Boris Johnson", "Danny Devito", "David Cameron")
        response = self.play(question)
        self.assert_names(response, names)
        self.assertEqual(chat_policy(question).intent, "chat")
        follow = "answer the question who would you kiss who would you marry and who would you kill?"
        self.assertEqual(response.splitlines()[1:], self.play(follow, (1, 8)).splitlines()[1:])
        self.assertNotIn("Boris", self.play(follow, (8, 2)))

    def test_any_names_and_quoted_delimiters(self):
        for text, names in [
            ("KMK: 李小龍, Søren Kierkegaard, أحمد محمد", ("李小龍", "Søren Kierkegaard", "أحمد محمد")),
            ("kiss marry kill: O'Connor; Jean-Luc; अजय", ("O'Connor", "Jean-Luc", "अजय")),
            ('KMK: "Smith, Jr.", "Rock and Roll", D’Angelo', ("Smith, Jr.", "Rock and Roll", "D’Angelo")),
            ("KMK: Alpha\nBeta\nΓάμμα", ("Alpha", "Beta", "Γάμμα")),
            ("KMK: Léo, Aoife, and X Æ A-12", ("Léo", "Aoife", "X Æ A-12")),
        ]:
            self.assert_names(self.play(text), names)

    def test_pending_and_duplicate(self):
        self.assertIn("three names", self.play("Kiss marry kill"))
        self.assertIsNone(self.play("why do aeroplanes fly?"))
        self.assert_names(self.play("Wendy, Dave, Niamh"), ("Wendy", "Dave", "Niamh"))
        self.assertIn("different names", self.play("KMK: Ana, ANA, Lee"))
        self.assertIn("different names", self.play("KMK: É, E\u0301, Lee"))
        self.assertIn("different names", self.play("KMK: <@123>, Name, Other"))

    def test_safety_and_clean_mode(self):
        self.assertIsNone(game_request("I want to kill someone"))
        self.assertIsNone(self.play("I want to kill someone"))
        self.assertIsNone(self.play("KMK: Alice, Bob, Claire", recent=["I feel hopeless"]))
        clean = self.play("KMK: Alice, Bob, Claire", profile={"banter": "no"})
        self.assertTrue(clean.startswith("My game picks:"))
        self.assertNotIn("fuck", clean)

    def test_expiry_and_clear(self):
        follow = "who would you kiss who would you marry and who would you kill?"
        self.play("KMK: Alice, Bob, Claire")
        self.now += 60
        self.assertIn("three names", self.play(follow, (1, 8)))
        self.play("KMK: Alice, Bob, Claire")
        self.games.clear(self.key)
        self.assertIn("three names", self.play(follow, (1, 8)))

    def test_other_games(self):
        self.assertIn("Truth or dare?", self.play("truth or dare"))
        self.assertIsNotNone(self.play("dare"))
        self.assertIn("spot the lie", self.play("two truths and a lie"))
        self.assertIn("The lie is", self.play("B"))
        self.assertIn("Your round", self.play("never have I ever"))
        self.assertIn("Fair enough", self.play("I have"))
        self.assertIn("A)", self.play("this or that"))
        self.assertIn("You picked", self.play("A"))
        self.assertIn("I'll go with", self.play("Would you rather fly or drive?"))


class PartyDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_no_inference_or_research(self):
        import bot
        with tempfile.TemporaryDirectory() as folder:
            instance = bot.DodgyDaveBot()
            instance.memory = ConversationMemory(Path(folder)/"test.db")
            instance.memory.initialize()
            instance.process_commands = AsyncMock()
            instance.deliver = AsyncMock()
            def message(text, uid):
                return SimpleNamespace(author=SimpleNamespace(id=uid, bot=False, display_name="Lew"),
                    channel=SimpleNamespace(id=11), webhook_id=None, content=text, reference=None, reply=AsyncMock())
            with patch.object(bot, "COMPLAINT_CHANNEL_ID", 11), patch.object(bot, "COOLDOWN_SECONDS", 0), \
                 patch.object(bot, "ask_live", AsyncMock(side_effect=AssertionError("no inference"))) as ai, \
                 patch.object(bot, "research_answer", AsyncMock(side_effect=AssertionError("no search"))) as research:
                await instance.on_message(message("Hey Dave, Kiss, Marry, Kill\n\nWith Boris Johnson, Danny Devito and David Cameron", 22))
                reply = instance.deliver.call_args.args[2]
                self.assertIn("Eliminate (game only)", reply)
                await instance.on_message(message("answer the question who would you kiss who would you marry and who would you kill?", 23))
                self.assertEqual(reply.splitlines()[1:], instance.deliver.call_args.args[2].splitlines()[1:])
                ai.assert_not_awaited()
                research.assert_not_awaited()
