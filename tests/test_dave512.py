import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager

from chat_policy import chat_policy, followup
from conversation import phrase_request, runtime_reply, frustration_feedback, suppress_fillers
from memory import ConversationMemory
from research import ResearchSettings, auto_research

class Conversation512(unittest.TestCase):
    def test_followups(self):
        for text in ("Why does that make you different to everyone else?", "How does it work?",
                     "Why is this important?", "When did that happen?"):
            self.assertTrue(followup(text), text)
            self.assertTrue(chat_policy(text).use_history, text)
            self.assertFalse(auto_research(ResearchSettings(mode="auto"),text,chat_policy(text)))
        self.assertFalse(followup("Why do aircraft fly?"))
        self.assertFalse(followup("What is gravity?"))

    def test_model_identity(self):
        model = "nemotron-3.5-bolt:e2b"
        self.assertIn(model,runtime_reply("what model are you using?",model,4096))
        self.assertIn("4096",runtime_reply("what is your model?",model,4096))
        q = "why does that make you different to everyone else?"
        self.assertIn("not automatically smarter",runtime_reply(q,model,4096,["What is the Nemotron model?"]))
        self.assertIsNone(runtime_reply(q,model,4096,["What's your favourite aircraft?"]))
        self.assertIn("qwen2.5:1.5b",runtime_reply("what is your model?","qwen2.5:1.5b",2048))

    def test_phrase_and_feedback(self):
        for value in ("dont innit me you muppet","Dave, don't say innit","Stop using 'innit' please"):
            self.assertEqual(phrase_request(value),("innit",True))
        self.assertEqual(phrase_request("You can say innit again"),("innit",False))
        self.assertIsNone(phrase_request("What does 'innit' mean?"))
        self.assertTrue(frustration_feedback("mate, ive upgraded your brain and you still dont understand a simple question"))
        self.assertFalse(frustration_feedback("Why do aircraft fly?"))
        self.assertEqual(suppress_fillers("I'm here, innit?",("innit",)),"I'm here?")
        self.assertEqual(suppress_fillers("proper noun",("innit",)),"proper noun")

    def test_phrase_preference_storage(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"m.db"
            m=ConversationMemory(path,automatic=True)
            m.initialize()
            k=(1,2)
            self.assertFalse(m.set_speech_choice(k,"innit",True))
            m.set_profile(k,True)
            self.assertTrue(m.set_speech_choice(k,"innit",True))
            m=ConversationMemory(path,automatic=True);m.initialize()
            self.assertEqual(m.speech_choices(k),("innit",))
            self.assertEqual(m.speech_choices((1,3)),())
            self.assertEqual(m.speech_choices((2,2)),())
            m.set_profile(k,False)
            m.set_profile(k,True)
            self.assertEqual(m.speech_choices(k),())

class Discord512(unittest.IsolatedAsyncioTestCase):
    async def test_screenshot_sequence_and_followup(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with tempfile.TemporaryDirectory() as d:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(d)/"m.db",automatic=True)
            b.memory.initialize()
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            def msg(text,uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,name="lew",display_name="Lew"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,content=text,reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"OLLAMA_MODEL","nemotron-3.5-bolt:e2b"),patch.object(bot,"ask_live",AsyncMock(return_value="The answer is based on that topic, innit?")) as ai,patch.object(bot,"research_answer",AsyncMock()) as research:
                await b.on_message(msg("what is the nemotron model?"))
                self.assertIn("nemotron-3.5-bolt:e2b",b.deliver.call_args.args[2])
                await b.on_message(msg("why does that make you different to everyone else?"))
                self.assertIn("tailored to your server",b.deliver.call_args.args[2])
                await b.on_message(msg("mate, you still dont understand a simple question"))
                self.assertIn("Sorry",b.deliver.call_args.args[2])
                await b.on_message(msg("dont innit me you muppet"))
                self.assertIn("avoid",b.deliver.call_args.args[2])
                self.assertEqual(b.memory.speech_choices((11,22)),("innit",))
                ai.assert_not_awaited()
                research.assert_not_awaited()
                with patch.object(bot,"COOLDOWN_SECONDS",30), patch.object(asyncio.get_running_loop(),"time",return_value=5):
                    await b.on_message(msg("what is your model?",24))
                    self.assertIn("nemotron-3.5-bolt:e2b",b.deliver.call_args.args[2])
                b.memory.append((11,22),"How do aircraft fly?","Wings generate lift.")
                await b.on_message(msg("Why does that happen?"))
                prompt=str(ai.call_args.args[0])
                self.assertIn("Wings generate lift",prompt)
                self.assertIn("How do aircraft fly",prompt)
                self.assertNotIn("innit",b.deliver.call_args.args[2])
                await b.on_message(msg("Why does that happen?",23))
                self.assertNotIn("Wings generate lift",str(ai.call_args.args[0]))
