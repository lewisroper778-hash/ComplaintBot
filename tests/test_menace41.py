"""Natural chat entertainment, scope, opt-out and integration regressions."""
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from entertainment import ConversationGames, game_request
from chat_policy import chat_policy
from personality import PersonalitySettings, entertainment_style, extract_fact, tone_instruction
from memory import ConversationMemory
from research import ResearchSettings, auto_research


class GameTests(unittest.TestCase):
    def setUp(self):
        self.now = 10
        self.games = ConversationGames(capacity=2, ttl=60, rng=random.Random(1), clock=lambda: self.now)
        self.key = (11, 22)
        self.settings = PersonalitySettings()

    def play(self, text, key=None, profile=None, recent=(), replies=()):
        return self.games.respond(key or self.key, text, profile or {}, self.settings, recent, replies)

    def test_quiz_scores_three_unique_questions(self):
        self.assertIn("Question 1/3", self.play("Dave, give us a quiz!"))
        state = self.games.games[self.key]
        self.assertEqual(len(set(state.items)), 3)
        self.assertIn("Question 2/3", self.play("ABC"[state.items[0][2]]))
        self.assertIn("Question 3/3", self.play("ABC"[(state.items[1][2]+1)%3]))
        self.assertIn("2/3", self.play(state.items[2][1][state.items[2][2]]))
        self.assertNotIn(self.key, self.games.games)

    def test_riddle_guess_and_surrender(self):
        self.assertIn("guess", self.play("tell me a riddle"))
        self.assertIsNone(self.play("How do aeroplanes fly?"))
        answer = self.games.games[self.key].items[0][1][0]
        self.assertIn("Correct", self.play(answer))
        self.play("another riddle")
        self.assertIn("answer is", self.play("I give up"))

    def test_number_game_and_choice(self):
        self.assertIn("1 and 20", self.play("let's play a game"))
        answer = self.games.games[self.key].items[0]
        self.assertIn("Correct", self.play(str(answer)))
        self.assertIn("Would you rather", self.play("I'm bored"))
        self.assertIn("picked", self.play("B"))
        self.assertIsNone(self.play("B"))

    def test_scope_expiration_eviction_and_stop(self):
        self.play("quiz me")
        self.assertIsNone(self.play("A", key=(11, 23)))
        self.assertIsNone(self.play("A", key=(12, 22)))
        self.play("quiz me", key=(11, 23))
        self.play("quiz me", key=(11, 24))
        self.assertNotIn(self.key, self.games.games)
        self.now += 61
        self.assertIsNone(self.play("A", key=(11,23)))
        self.play("quiz me")
        self.assertIn("stopped", self.play("stop game"))
        self.assertNotIn(self.key, self.games.games)

    def test_safe_modes_and_serious_context(self):
        self.assertIsNone(self.play("I'm bored", profile={"banter":"no"}))
        self.play("quiz me", profile={"banter":"no"})
        state = self.games.games[self.key]
        reply = self.play("ABC"[state.items[0][2]], profile={"banter":"no"})
        self.assertNotIn("Bloody", reply)
        self.assertIsNone(self.play("A", recent=["I'm feeling down"]))
        self.assertNotIn(self.key, self.games.games)
        self.assertIsNone(self.play("quiz me", recent=["My dad died"]))

    def test_avoid_recent_question(self):
        first = self.play("tell me a riddle")
        self.play("I give up")
        second = self.play("tell me a riddle", replies=(first,))
        self.assertNotEqual(first, second)

    def test_routes_not_research(self):
        settings = ResearchSettings(mode="auto")
        for request in ("give us a quiz", "tell me a riddle", "let's play a game", "would you rather",
                        "tell us a funny story", "What are you doing?", "What's our running joke?", "tell us a secret"):
            with self.subTest(request=request):
                self.assertNotEqual(chat_policy(request).intent,"factual")
                self.assertFalse(auto_research(settings,request,chat_policy(request)))
        self.assertIsNone(game_request("how do you play a quiz?"))
        self.assertEqual(chat_policy("What is the history of quizzes?").intent, "factual")


class ToneTests(unittest.TestCase):
    def test_defaults_and_overrides(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(PersonalitySettings.from_env(), PersonalitySettings(100,100,100,85))
        with patch.dict("os.environ", {"DAVE_SWEARING":"0","DAVE_SARCASM":"10"}, clear=True):
            self.assertEqual(PersonalitySettings.from_env().swearing,0)
            self.assertEqual(PersonalitySettings.from_env().sarcasm,10)

    def test_variation_and_serious(self):
        settings=PersonalitySettings()
        styles={entertainment_style("game lost "+str(i),{},settings) for i in range(30)}
        self.assertGreater(len(styles),3)
        self.assertIn("counterargument", entertainment_style("let's debate",{},settings))
        self.assertIn("aviation humour", entertainment_style("airport",{},settings).lower())
        self.assertEqual(entertainment_style("I feel down",{},settings),"")
        self.assertEqual(entertainment_style("hello",{"banter":"no"},settings),"")
        self.assertEqual(entertainment_style("how does radar work",{},settings,intent="factual"),"")
        self.assertIn("No teasing",tone_instruction("you're getting on my nerves",{},settings))

    def test_nickname_history_not_replayed(self):
        self.assertEqual(extract_fact("Dave, my nickname is Captain Bollocks"), ("name","Captain Bollocks"))
        self.assertIsNone(extract_fact("my nickname is secret token"))
        with tempfile.TemporaryDirectory() as folder:
            memory=ConversationMemory(Path(folder)/"test.db")
            memory.initialize()
            key=(1,2)
            memory.append(key,"Call me Captain Bollocks","Got it")
            self.assertEqual(memory.prompt_history(key,"Captain Bollocks",8),([],[]))
            self.assertEqual(memory.count(key),1)


class DiscordIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_normal_messages_drive_games_nickname_and_utility(self):
        import bot
        with tempfile.TemporaryDirectory() as folder:
            instance=bot.DodgyDaveBot()
            instance.memory=ConversationMemory(Path(folder)/"test.db")
            instance.memory.initialize()
            instance.process_commands=AsyncMock()
            instance.deliver=AsyncMock()
            def message(text, uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,display_name="Lew"),
                    channel=SimpleNamespace(id=11),webhook_id=None,content=text,reference=None,
                    reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                patch.object(bot,"ask_live",AsyncMock(side_effect=AssertionError("no AI call"))) as ai:
                await instance.on_message(message("give us a quiz"))
                self.assertIn("Question 1/3",instance.deliver.call_args.args[2])
                answer="ABC"[instance.games.games[(11,22)].items[0][2]]
                await instance.on_message(message(answer))
                self.assertIn("Question 2/3",instance.deliver.call_args.args[2])
                await instance.on_message(message("2+2"))
                self.assertIn("4",instance.deliver.call_args.args[2])
                await instance.on_message(message("Call me Captain Bollocks"))
                self.assertEqual(instance.memory.facts((11,22)),{})
                instance.memory.set_profile((11,22),True)
                await instance.on_message(message("Call me Captain Bollocks"))
                self.assertEqual(instance.memory.facts((11,22))["name"],"Captain Bollocks")
                self.assertEqual(instance.memory.facts((11,23)),{})
                await instance.on_message(message("stop game"))
                self.assertNotIn((11,22),instance.games.games)
                ai.assert_not_awaited()
                self.assertEqual(instance.chat_errors,0)
