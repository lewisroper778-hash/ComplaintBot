import json
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from chat_policy import chat_policy, followup, revision
from memory import ConversationMemory
from personality import context_mode, extract_fact, memory_request, relevant_profile, corrected_preference
from research import auto_research, ResearchSettings
from instant_banter import top_bottom_reply
from personality import PersonalitySettings


class ContextTests(unittest.TestCase):
    def test_hypotheticals_jokes_and_real_requests(self):
        for text in ("What if London had no airports?", "Imagine that I own an A321", "Pretend I fly to Mars",
                     "My favourite aircraft is a flying toaster lol", "My favourite food is cardboard, just kidding"):
            self.assertIsNone(extract_fact(text))
            self.assertFalse(auto_research(ResearchSettings(mode="auto"), text, chat_policy(text)))
        self.assertEqual(context_mode("What if the Earth had two moons?"), "hypothetical")
        self.assertEqual(context_mode("Why do aeroplanes fly?"), "ordinary")
        self.assertEqual(chat_policy("Write a story about a plane").num_predict, 1200)
        self.assertEqual(chat_policy("Why do planes fly?").intent, "factual")
        for text in ("make it shorter", "what does that mean?", "No, I meant A321", "can you explain that again?"):
            self.assertTrue(followup(text), text)
            self.assertTrue(revision(text), text)
            self.assertFalse(auto_research(ResearchSettings(mode="auto"), text, chat_policy(text)))

    def test_top_bottom_house_joke(self):
        settings = PersonalitySettings()
        want = "What goes on in mine and Harry's bedroom stays in our bedroom, mush. None of your business unless you pay the £30 OnlyFans fee: www.onlyfans.com (Just a joke — no actual account or fee.)"
        for text in ("Are you top or bottom?", "Dave, are you a top or a bottom?",
                     "Hey Dave, bottom or top?", "Would you rather be a top or bottom?"):
            self.assertEqual(top_bottom_reply(text, {}, settings), want)
        for text in ("Is the top or bottom shelf better?", "Should I use the top or bottom port?",
                     "Are you top or bottom of the leaderboard?", "Explain top or bottom"):
            self.assertIsNone(top_bottom_reply(text, {}, settings))
        self.assertEqual(top_bottom_reply("top or bottom?", {"banter":"no"}, settings), "That's private in our fictional relationship. I'm an AI and don't have a real sex life.")
        self.assertEqual(top_bottom_reply("top or bottom?", {}, settings, ["I'm struggling"]), "That's private in our fictional relationship. I'm an AI and don't have a real sex life.")

    def test_preferences_and_scope(self):
        for field, value in (("favourite_airline", "easyJet"), ("favourite_food", "pizza"),
                             ("favourite_music", "rock"), ("favourite_game_mode", "Zero Build"),
                             ("current_project", "Minecraft city")):
            label = field.replace("_", " ")
            self.assertEqual(extract_fact(f"My {label} is {value}"), (field, value))
            self.assertEqual(memory_request(f"What's my {label}?"), ("recall", field))
            self.assertEqual(memory_request(f"Forget my {label}"), ("delete", field))
        self.assertIsNone(memory_request("What is Lew's favourite food?"))
        self.assertIsNone(corrected_preference("I meant A350", "my favourite aircraft is A321", {"favourite_aircraft":"A320"}))
        self.assertEqual(corrected_preference("No, I meant A350", "my favourite aircraft is A321",
                                              {"favourite_aircraft":"A321"}), ("favourite_aircraft","A350"))
        self.assertEqual(relevant_profile({"favourite_aircraft":"A321","favourite_food":"pizza"},
                                          "Explain the A321"), {"favourite_aircraft":"A321"})

    def test_scope_retrieval_and_joke_retraction(self):
        with tempfile.TemporaryDirectory() as folder:
            m = ConversationMemory(Path(folder)/"test.db")
            m.initialize()
            k = (1, 2)
            m.set_profile(k, True)
            m.append(k, "I have a flying aircraft made of cheese", "Amazing aircraft")
            m.append(k, "I was only joking", "Got it")
            m.append(k, "Imagine that Iceland is on Mars", "Fiction")
            m.append(k, "What is a jet engine?", "An engine description")
            m.append((1, 3), "jet engines private", "Other user")
            m.append((2, 2), "jet engines private", "Other channel")
            self.assertEqual(m.relevant(k, "flying cheese aircraft", 8), [])
            self.assertEqual(m.prompt_history(k, "Iceland Mars", 8), ([], []))
            history, _ = m.prompt_history(k, "make it shorter", 2)
            self.assertEqual(history[-1]["content"], "An engine description")
            _, user = m.prompt_history(k, "jet engines", 8, factual=True, profile_enabled=True)
            self.assertEqual(user, ["What is a jet engine?"])
            self.assertEqual(m.summary(k, "jet engines"), ["What is a jet engine?"])
            self.assertEqual(m.count(k), 4)  # raw history preserved


class ContextDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_pref_recall_correction_and_joke_retraction(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            instance = bot.DodgyDaveBot()
            instance.memory = ConversationMemory(Path(folder)/"test.db")
            instance.memory.initialize()
            instance.memory.set_profile((11, 22), True)
            instance.process_commands = AsyncMock()
            instance.deliver = AsyncMock()
            def message(text, uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,display_name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,content=text,reference=None,reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"RESEARCH_SETTINGS",ResearchSettings(mode="auto")), \
                 patch.object(bot,"research_answer",AsyncMock(return_value="external")) as research, \
                 patch.object(bot,"ask_live",AsyncMock(return_value="model answer")) as ai:
                for content in ("My favourite aircraft is A321", "No, I meant A350", "What's my favourite aircraft?"):
                    await instance.on_message(message(content))
                self.assertIn("A350", instance.deliver.call_args.args[2])
                await instance.on_message(message("What's my favourite aircraft?",23))
                self.assertNotIn("A350",instance.deliver.call_args.args[2])
                await instance.on_message(message("My favourite food is cardboard"))
                await instance.on_message(message("I was only joking"))
                self.assertNotIn("favourite_food",instance.memory.facts((11,22)))
                await instance.on_message(message("Forget my favourite aircraft"))
                self.assertNotIn("favourite_aircraft",instance.memory.facts((11,22)))
                await instance.on_message(message("Hey Dave, are you a top or a bottom?", 25))
                self.assertEqual(instance.deliver.call_args.args[2], "What goes on in mine and Harry's bedroom stays in our bedroom, mush. None of your business unless you pay the £30 OnlyFans fee: www.onlyfans.com (Just a joke — no actual account or fee.)")
                ai.assert_not_awaited()
                await instance.on_message(message("Make it shorter",24))
                self.assertIn("Which message",instance.deliver.call_args.args[2])
                await instance.on_message(message("What if London had no airports?"))
                self.assertIn("realistic assumptions",ai.call_args.args[0][0]["content"])
                await instance.on_message(message("Make it shorter"))
                self.assertIn("Revise the immediately",ai.call_args.args[0][0]["content"])
                self.assertIn("model answer",str(ai.call_args.args[0]))
                research.assert_not_awaited()
