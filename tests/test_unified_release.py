"""Integration handoff: both PRs' features in a single release."""
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from brain import CANON, DaveIdentity
from chat_policy import SYSTEM_PROMPT, LLAMA_SYSTEM_PROMPT
from memory import ConversationMemory
from ollama_client import bounded_messages, fit_prediction, message_cost
from personality import PersonalitySettings


class UnifiedCanonTests(unittest.TestCase):
    def test_harry_identity_and_prompt_budget(self):
        d = DaveIdentity()
        for q in ("Tell me about your husband", "Describe Harry", "Is Harry Lewis?"):
            for _ in range(3):
                answer = d.reply(q, {"name": "Harry"}, PersonalitySettings())
                for fact in ("he/him/his", "AI", "aviation", "gaming", "Lewis", "fictional"):
                    self.assertIn(fact.casefold(), answer.casefold(), q)
        for q in ("What are Harry's pronouns?", "What gender is your husband?"):
            answer = d.reply(q, {}, PersonalitySettings())
            self.assertIn("he/him/his", answer)
            self.assertIn("male", answer)
        self.assertIsNone(d.reply("What are my husband's pronouns?", {}, PersonalitySettings()))
        self.assertEqual(d.reply("Are you Harry?", {}, PersonalitySettings()), "I'm Dave, not Harry.")
        self.assertIsNone(d.reply("What did he get you?", {}, PersonalitySettings(),
                                  ["What did Harry get you for Christmas?", "I met my friend Tom"]))
        for prefix in (SYSTEM_PROMPT, LLAMA_SYSTEM_PROMPT):
            system = prefix + " " + d.instruction()
            self.assertIn(CANON.harry_character, system)
            self.assertIn("hand-heart", system)
            self.assertIn("final music lift", system)
            messages = [{"role": "system", "content": system}]
            for i in range(12):
                messages.extend(({"role": "user", "content": f"Earlier question {i} " + "words " * 120},
                                 {"role": "assistant", "content": "Earlier answer " + "words " * 120}))
            messages.append({"role": "user", "content": "What colour was it?"})
            budget = fit_prediction(messages, 4096, 400)
            self.assertGreater(budget, 0)
            packed = bounded_messages(messages, 4096, budget)
            self.assertLessEqual(sum(map(message_cost, packed)) + budget + 96, 4096)
            self.assertEqual(packed[0]["content"], system)
            self.assertIn("Earlier question 11", str(packed))


class UnifiedDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_release_preserves_memory_photos_canon_and_followups(self):
        import bot
        from PIL import Image

        @asynccontextmanager
        async def typing():
            yield

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.db"
            selfie = Path(folder) / "selfie.png"
            present = Path(folder) / "present.png"
            Image.new("RGB", (32, 32), "red").save(selfie)
            Image.new("RGB", (32, 32), "pink").save(present)
            key, other = (11, 22), (11, 23)
            original = ConversationMemory(path, automatic=True)
            original.initialize()
            original.set_profile(key, True)
            original.remember(key, "favourite_aircraft", "A321")
            original.set_profile(other, False)

            def make_bot():
                instance = bot.DodgyDaveBot()
                instance.memory = ConversationMemory(path, automatic=True)
                instance.memory.initialize()
                instance.deliver = AsyncMock()
                instance.process_commands = AsyncMock()
                instance.cloud_answer_for_message = AsyncMock()
                return instance

            def msg(text, uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid, bot=False, name="tester", display_name="Harry"),
                    channel=SimpleNamespace(id=11, typing=typing), webhook_id=None, content=text,
                    reference=None, attachments=[], reply=AsyncMock(return_value=SimpleNamespace(id=777)))

            with patch.object(bot, "COMPLAINT_CHANNEL_ID", 11), patch.object(bot, "COOLDOWN_SECONDS", 0), \
                 patch.object(bot, "ADDRESS_ONLY", False), patch.object(bot, "IDENTITY", DaveIdentity()), \
                 patch.object(bot, "INFERENCE_SETTINGS", bot.InferenceSettings(context=4096)), \
                 patch.object(bot, "ask_live", AsyncMock(return_value="Turquoise.")) as ai, \
                 patch.object(bot, "research_answer", AsyncMock()) as research, \
                 patch.dict("os.environ", {"DAVE_SELFIE_PATH": str(selfie), "DAVE_PRESENT_PATH": str(present)}):
                b = make_bot()
                await b.on_message(msg("Dave remember this - my favourite colour is blue"))
                self.assertIn("Saved 1", b.deliver.call_args.args[2])
                b = make_bot()
                await b.on_message(msg("What are Harry's pronouns?", 23))
                self.assertIn("he/him/his", b.deliver.call_args.args[2])
                await b.on_message(msg("Who is your husband?", 23))
                self.assertIn("Harry", b.deliver.call_args.args[2])
                await b.on_message(msg("What's my favourite colour?"))
                self.assertIn("blue", b.deliver.call_args.args[2])
                self.assertEqual(b.memory.facts(key), {"favourite_aircraft": "A321", "favourite_colour": "blue"})
                self.assertTrue(b.memory.opted_out(other))
                self.assertEqual(b.memory.facts(other), {})
                b.photo_rotation.shuffle = lambda items: items.reverse()
                for q, name in (("Send me a selfie", "Dave_Selfie.png"),
                                ("Show me what Harry got you for Christmas", "Dave_Christmas_Present.png")):
                    message = msg(q, 23)
                    await b.on_message(message)
                    message.reply.assert_awaited_once()
                    self.assertEqual(message.reply.call_args.kwargs["file"].filename, name)
                ai.assert_not_awaited()
                b.memory.append(key, "My suitcase arrived today", "Have a great trip.")
                b.memory.append(key, "It is turquoise", "That will stand out.")
                await b.on_message(msg("What colour was it?"))
                ai.assert_awaited_once()
                messages, _, budget, _ = ai.call_args.args
                self.assertIn("It is turquoise", str(messages))
                self.assertIn(CANON.harry_pronouns, messages[0]["content"])
                packed = bounded_messages(messages, 4096, budget)
                self.assertLessEqual(sum(map(message_cost, packed)) + budget + 96, 4096)
                research.assert_not_awaited()
                b.cloud_answer_for_message.assert_not_awaited()

