import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch
from brain import DaveIdentity
from personality import PersonalitySettings, extract_fact, memory_request, relevant_profile

class OwnershipTests(unittest.TestCase):
    def test_own_vs_user_questions(self):
        d = DaveIdentity()
        settings = PersonalitySettings()
        profile = {"favourite_aircraft":"A321","name":"Harry"}
        for question in ("Dave, what's your favourite plane?", "What is your favorite aircraft?", "What is Dave's favourite airplane?", "Which plane do you like most?"):
            result = d.reply(question, profile, settings)
            self.assertIn("A350", result)
            self.assertNotIn("A321", result)
            self.assertNotIn("Harry", result)
        self.assertIsNone(d.reply("What's my favourite plane?", profile, settings))
        self.assertEqual(memory_request("What's my favourite plane?"), ("recall","favourite_aircraft"))
        self.assertEqual(extract_fact("My favourite plane is A321"), ("favourite_aircraft","A321"))
        self.assertEqual(relevant_profile(profile, "What's your favourite aircraft?"), {})
        self.assertIsNone(d.reply("What's your favourite plane and explain lift?", profile, settings))
        self.assertIsNone(d.reply("What's my favourite plane and yours?", profile, settings))
        self.assertIn("Minecraft", d.reply("What's your favourite game?", profile, settings))
        self.assertEqual(d.reply("Are you Harry?", profile, settings), "I'm Dave, not Harry.")
        self.assertIn("Who do you mean",d.reply("What's his favourite plane?", profile, settings))
        self.assertEqual(d.reply("What did I just ask you?", profile, settings, ["What's the weather?"]), "You just said: What's the weather?")

class OwnershipDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_speakers_with_distinct_preferences(self):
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
            for uid, plane in ((22,"A321"),(23,"Boeing 747")):
                instance.memory.set_profile((11,uid), True)
                instance.memory.remember((11,uid),"favourite_aircraft",plane)
            def msg(content, uid):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,display_name="Harry" if uid==22 else "Leo"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,content=content,reference=None,reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), patch.object(bot,"ask_live",AsyncMock()) as ai:
                for uid, plane in ((22,"A321"),(23,"Boeing 747")):
                    await instance.on_message(msg("Dave, what's your favourite plane?", uid))
                    self.assertIn("A350",instance.deliver.call_args.args[2])
                    await instance.on_message(msg("Dave, what's my favourite plane?",uid))
                    self.assertIn(plane,instance.deliver.call_args.args[2])
                    await instance.on_message(msg("Dave, are you Harry?",uid))
                    self.assertEqual(instance.deliver.call_args.args[2],"I'm Dave, not Harry.")
                ai.assert_not_awaited()
