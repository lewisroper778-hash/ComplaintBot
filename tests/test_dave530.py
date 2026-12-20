"""Regression tests for the consolidated reliability and local reasoning release."""
import asyncio
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from adaptive import safe_turn
from chat_policy import chat_policy, continuation
from conversation_upgrade import retry_request
from memory import ConversationMemory
from ollama_client import InferenceSettings, OllamaClient, continuation_prompt, bounded_messages, fit_prediction, message_cost
from reasoning_tools import inventory_question, passenger_manifest

MANIFEST = (
    "An Airbus A321 has 220 seats and departs with 85% of its seats occupied. "
    "At its first stop, 20% of the passengers disembark, rounded down to the nearest whole passenger, and 46 new passengers board. "
    "At its second stop, 30 passengers disembark and 25 board. "
    "Each remaining passenger has a baggage allowance of 23 kg. "
    "Answer the following: 1. How many passengers are onboard after each stop? "
    "2. What is the final load factor to two decimal places? "
    "3. What is the combined baggage allowance in kilograms? "
    "4. How many empty seats remain? "
    "5. If the aircraft burns 2,650 kg of fuel per hour during a 3-hour 42-minute flight, how much fuel does it burn? "
    "Show your calculations, check your answers and explain why baggage allowance isn't necessarily the actual baggage weight."
)


class Reasoning(unittest.TestCase):
    def test_manifest_exact_and_generalised(self):
        answer = passenger_manifest(MANIFEST)
        for expected in ("187 passengers", "187 − 37 + 46 = **196**", "196 − 30 + 25 = **191**",
                         "86.82%", "4393 kg", "**29**", "9805 kg", "3.7 h"):
            self.assertIn(expected, answer)
        case = ("A plane has 100 seats with 80% of the seats occupied. "
                "At the first stop, 25% of passengers leave and 5 board. "
                "What is the final load factor?")
        self.assertIn("65.00%", passenger_manifest(case))

    def test_manifest_declines_ambiguous_or_unknown(self):
        for bad in (MANIFEST.replace("220 seats", "221 seats"),
                    MANIFEST.replace("46 new passengers", "100 new passengers"),
                    MANIFEST.replace(", rounded down to the nearest whole passenger", ""),
                    MANIFEST.replace("3-hour 42-minute", "3-hour 99-minute"),
                    MANIFEST + " How much does the aircraft weigh?"):
            self.assertIsNone(passenger_manifest(bad))

    def test_inventory_uses_only_contiguous_own_statements(self):
        q = "How many apples do I have left?"
        def user(text): return {"role":"user","content":text}
        initial = user("I have 15 apples.")
        move = user("I just gave Tom 4 of them.")
        false_answer = {"role":"assistant","content":"You have 400 apples."}
        self.assertIn("**11 apples**", inventory_question(q,[initial,false_answer,move]))
        self.assertIn("**13 apples**", inventory_question(q,[initial,move,user("I bought 2 apples")]))
        for history in ([false_answer,move], [initial,user("I gave Tom 4")],
                        [initial,user("Actually I was joking"),move],
                        [initial,user("I lost 20 apples")], [initial,user("I bought 4 pears")]):
            self.assertIsNone(inventory_question(q,history))

    def test_private_patterns(self):
        for value in ("a"*64, "192.168.0.108", "ghp_"+"a"*30, "sk-"+"a"*30,
                      "eyJ"+"a"*20+".abcd.efgh"):
            self.assertFalse(safe_turn(value))
        self.assertTrue(safe_turn("Airbus A321 has 220 seats."))

    def test_continuation_and_retry(self):
        for text in ("Continue", "Dave, carry on please", "finish your answer"):
            self.assertTrue(continuation(text))
            self.assertTrue(chat_policy(text).use_history)
        self.assertFalse(continuation("Continue the railway construction"))
        self.assertTrue(retry_request("Dave, check your maths"))
        messages = [{"role":"system","content":"Be accurate"},
                    {"role":"user","content":"Previous question"},
                    {"role":"assistant","content":"Previous answer"},
                    {"role":"user","content":"Context data: " + "a"*5000 + "\nMessage: Explain lift in detail."}]
        result = continuation_prompt(messages,"First part." + "b"*4000 + " LAST STEP")
        self.assertIn("Explain lift in detail.",result[-1]["content"])
        self.assertIn("LAST STEP",result[-1]["content"])
        budget = fit_prediction(result,4096,500)
        packed = bounded_messages(result,4096,budget)
        self.assertLessEqual(sum(map(message_cost,packed))+budget+96,4096)
        self.assertEqual(packed[-1],result[-1])

    def test_diagnostics_numeric_only(self):
        client = OllamaClient("http://localhost","qwen2.5:1.5b",InferenceSettings())
        client.record_metrics({"prompt_eval_count":123,"eval_count":50,"eval_duration":5_000_000_000},1.5)
        self.assertEqual((client.last_prompt_tokens,client.last_output_tokens,client.last_rate,client.last_latency),(123,50,10,1.5))
        client.record_metrics({"prompt_eval_count":"secret","eval_count":True},2)
        self.assertEqual((client.last_prompt_tokens,client.last_output_tokens), (0,0))


class BotReliability(unittest.IsolatedAsyncioTestCase):
    async def test_queue_limits_and_cancellation(self):
        import bot
        b = bot.DodgyDaveBot()
        key = (1,2)
        entered = asyncio.Event()
        async def queued():
            async with b.chat_slot(key) as admitted:
                self.assertTrue(admitted)
                entered.set()
        async with b.chat_slot(key) as accepted:
            self.assertTrue(accepted)
            task = asyncio.create_task(queued())
            await asyncio.sleep(0)
            self.assertIn(key,b.pending_chat)
            async with b.chat_slot(key) as extra:
                self.assertFalse(extra)
            async with b.chat_slot((1,3)) as other:
                self.assertTrue(other)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertNotIn(key,b.pending_chat)
            task = asyncio.create_task(queued())
            await asyncio.sleep(0)
        await task
        self.assertTrue(entered.is_set())
        self.assertEqual(b.queue_rejections,1)

    async def test_local_inventory_avoids_model_and_isolated(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            b = bot.DodgyDaveBot()
            b.memory = ConversationMemory(Path(folder)/"m.db",automatic=True)
            b.memory.initialize()
            for key in ((11,22),(11,23),(12,22)):
                b.memory.set_profile(key,True)
            b.memory.append((11,22),"I have 15 apples","Noted.")
            b.memory.append((11,22),"I gave Tom 4 of them","Wrong guess: 99 apples.")
            b.memory.append((11,23),"I have 50 apples","Noted.")
            b.memory.append((12,22),"I have 100 apples","Noted.")
            b.deliver = AsyncMock()
            b.process_commands = AsyncMock()
            def msg(uid):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,name="Lew",display_name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,
                    reference=None,content="Dave, how many apples do I have left?",reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"ask_live",AsyncMock(return_value="Noted.")) as ai:
                await b.on_message(msg(22))
                self.assertIn("**11 apples**",b.deliver.call_args.args[2])
                await b.on_message(msg(23))
                self.assertIn("**50 apples**",b.deliver.call_args.args[2])
                self.assertEqual(ai.await_count,0)
                self.assertEqual(b.local_reasoning_count,2)
