import unittest
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from adult_chat import adult_request, adult_messages
from memory import ConversationMemory

class AdultChatTests(unittest.IsolatedAsyncioTestCase):
    def test_routing(self):
        for q in ("Dave, what is sexual intercourse?", "Can you explain oral sex?", "What does bottom mean in sex?", "Explain consent"):
            self.assertEqual(adult_request(q),"discussion")
        self.assertEqual(adult_request("Tell me a sex joke"),"banter")
        self.assertEqual(adult_request("Dave, is Lew a bottom?"),"private")
        self.assertEqual(adult_request("Dave, send me a dick pic"),"media")
        for q in ("Remember I'm a bottom", "Dave, do you and Harry have sex?", "What is your sexuality?", "Are you top or bottom?", "Send me a selfie", "What is your favourite aircraft?"):
            self.assertIsNone(adult_request(q),q)
        self.assertEqual(len(adult_messages("What is intercourse?","discussion")),2)

    async def test_no_memory_or_persona_suffix(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content="Dave, what is sexual intercourse?",author=SimpleNamespace(id=22,bot=False,name="adamtheduke_",display_name="Adam"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"host_available_mib",return_value=2048),patch.object(bot,"ask_ollama",AsyncMock(return_value="Direct factual explanation.")) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(m)
                self.assertIn("Direct factual explanation",b.deliver.call_args.args[2])
                self.assertNotIn("Daddy",b.deliver.call_args.args[2])
                self.assertIn("anatomical terms",ask.call_args.args[0][0]["content"])
                self.assertEqual(len(ask.call_args.args[0]),2)
                self.assertEqual(b.memory.count((11,22)),0)
                for q,expected in (("Is Lew a bottom?","won't guess"),("Dave, send me a dick pic","ordinary selfies only")):
                    m.content=q
                    await b.on_message(m)
                    self.assertIn(expected,b.deliver.call_args.args[2])
                self.assertEqual(ask.await_count,1)
                live.assert_not_awaited()
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
