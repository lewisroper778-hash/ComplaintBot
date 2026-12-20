"""Regression coverage for Dave's multi-turn chat and explicit corrections."""
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from memory import ConversationMemory
from chat_policy import chat_policy, followup
from conversation_upgrade import retry_request
from ollama_client import bounded_messages, fit_prediction, message_cost
from reply_format import discord_math

QUESTION = ("An Airbus A321 has 220 seats and departs with 85% occupied. "
            "At the first stop 20% of the passengers leave, rounded down, then 46 board. "
            "At the second stop 30 leave and 25 board. Calculate the final load factor.")
RETRY = ("Dave, Harry identified a reasoning error. Re-read the original question carefully, "
         "identify your mistake independently and recalculate every affected answer.")
WRONG = "The final number is 184 passengers. " + "Calculation and assumptions. " * 30


class Continuity(unittest.TestCase):
    def test_math_followups_and_explicit_retry(self):
        self.assertTrue(retry_request(RETRY))
        self.assertTrue(followup("I just gave Tom 4 of them"))
        self.assertTrue(chat_policy("How many apples do I have left?").use_history)
        self.assertFalse(chat_policy(QUESTION).use_history)

    def test_chronological_memory_and_privacy(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "m.db"
            m = ConversationMemory(path, automatic=True)
            m.initialize()
            k = (1, 2)
            for scope in (k, (1, 3), (2, 2)):
                m.set_profile(scope, True)
            m.append(k, "I have 15 apples", "Noted.")
            m.append(k, "I gave Tom 4 of them", "You gave away four.")
            m.append((1, 3), "I have 8 pears", "Other user")
            m.append((2, 2), "I have bananas", "Other channel")
            m = ConversationMemory(path, automatic=True)
            m.initialize()
            history, _ = m.prompt_history(k, "How many apples do I have left?", 20, factual=True)
            self.assertEqual([v["content"] for v in history],
                             ["I have 15 apples", "Noted.", "I gave Tom 4 of them", "You gave away four."])
            m.append(k, QUESTION, WRONG)
            self.assertEqual(m.retry_target(k), (QUESTION, WRONG))
            self.assertEqual(m.reply_exchange(k, WRONG), (QUESTION, WRONG))
            self.assertIsNone(m.reply_exchange((1, 3), WRONG))
            m.append(k, "Ordinary question", "x"*1500+" my password is private")
            self.assertEqual(m.count(k), 3)
            m.set_profile(k, False)
            self.assertEqual(m.prompt_history(k, "What about that?", 20), ([], []))
            self.assertIsNone(m.reply_exchange(k, WRONG))

    def test_budget_keeps_latest_pair_and_original_input(self):
        system = {"role":"system", "content":"Be accurate. "*100}
        latest = {"role":"user", "content":"Please correct that answer."}
        q = {"role":"user", "content":QUESTION}
        a = {"role":"assistant", "content":"Wrong answer. "*3000}
        all_messages = [system, q, a, latest]
        budget = fit_prediction(all_messages, 4096, 1200)
        packed = bounded_messages(all_messages, 4096, budget)
        self.assertEqual([m["role"] for m in packed], ["system","user","assistant","user"])
        self.assertEqual(packed[0], system)
        self.assertEqual(packed[-1], latest)
        self.assertIn("220 seats", packed[1]["content"])
        self.assertIn("[excerpt]", packed[2]["content"])
        self.assertLessEqual(sum(map(message_cost, packed))+budget+96, 4096)
        self.assertNotIn("[excerpt]", a["content"])

    def test_discord_math(self):
        text = r"Result: $187 - \lfloor187 \times 0.2\rfloor = 150$. $\frac{191}{220}\times100\approx86.82\%$."
        rendered = discord_math(text)
        self.assertIn("187 × 0.2", rendered)
        self.assertIn("(191)/(220)×100≈86.82%", rendered)
        self.assertNotIn("$", rendered)
        self.assertEqual(discord_math("Costs $5 and $10."), "Costs $5 and $10.")
        self.assertEqual(discord_math(r"`$a \times b$`"), r"`$a \times b$`")


class BotContinuity(unittest.IsolatedAsyncioTestCase):
    async def test_followups_and_reconsideration_reach_model(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            b = bot.DodgyDaveBot()
            b.memory = ConversationMemory(Path(folder)/"m.db", automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22), True)
            b.deliver = AsyncMock()
            b.process_commands = AsyncMock()
            def msg(text, uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,name="Lew",display_name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,
                    reference=None,content=text,reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"INFERENCE_SETTINGS",bot.InferenceSettings(context=4096)), \
                 patch.object(bot,"RESEARCH_SETTINGS",bot.ResearchSettings(mode="off")), \
                 patch.object(bot,"ask_live",AsyncMock(return_value="Noted.")) as ai:
                await b.on_message(msg("Dave, I have 15 apples."))
                await b.on_message(msg("Dave, I just gave Tom 4 of them."))
                await b.on_message(msg("Dave, how many apples do I have left?"))
                prompt = str(ai.call_args.args[0])
                self.assertIn("15 apples", prompt)
                self.assertIn("4 of them", prompt)
                b.memory.append((11,22), QUESTION, WRONG)
                ai.return_value = r"Corrected: $187-37+46=196$."
                await b.on_message(msg(RETRY))
                prompt = str(ai.call_args.args[0])
                self.assertIn("220 seats", prompt)
                self.assertIn("184 passengers", prompt)
                self.assertNotIn("$", b.deliver.call_args.args[2])
                await b.on_message(msg(RETRY,23))
                self.assertIn("paste the question",b.deliver.call_args.args[2])

    async def test_uncached_reply_after_restart_and_other_user(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        class FakeMessage(SimpleNamespace):
            pass
        with tempfile.TemporaryDirectory() as folder:
            b = bot.DodgyDaveBot()
            b._connection.user = SimpleNamespace(id=999)
            b.memory = ConversationMemory(Path(folder)/"m.db", automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22), True)
            b.memory.set_profile((11,23), True)
            b.memory.append((11,22), QUESTION, WRONG)
            b.deliver = AsyncMock()
            b.process_commands = AsyncMock()
            parent = FakeMessage(id=456, author=SimpleNamespace(id=999),
                                 channel=SimpleNamespace(id=11), content=WRONG)
            channel = SimpleNamespace(id=11, typing=typing, fetch_message=AsyncMock(return_value=parent))
            def msg(uid):
                return FakeMessage(author=SimpleNamespace(id=uid,bot=False,name="Lew",display_name="Lew"),
                    channel=channel,webhook_id=None,content="Try again",
                    reference=SimpleNamespace(resolved=None,channel_id=11,message_id=456),
                    reply=AsyncMock())
            with patch.object(bot.discord,"Message",FakeMessage), patch.object(bot,"ADDRESS_ONLY",True), \
                 patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"INFERENCE_SETTINGS",bot.InferenceSettings(context=4096)), \
                 patch.object(bot,"RESEARCH_SETTINGS",bot.ResearchSettings(mode="off")), \
                 patch.object(bot,"ask_live",AsyncMock(return_value="Corrected result.")) as ai:
                await b.on_message(msg(22))
                channel.fetch_message.assert_awaited_with(456)
                self.assertIn("220 seats", str(ai.call_args.args[0]))
                self.assertIn("184 passengers",str(ai.call_args.args[0]))
                await b.on_message(msg(23))
                self.assertEqual(ai.await_count,1)
                self.assertIn("paste the question", b.deliver.call_args.args[2])
                b.memory.set_profile((11,22),False)
                await b.on_message(msg(22))
                self.assertEqual(ai.await_count,1)
