import unittest
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
from calculator import auto_decode_text
from memory import ConversationMemory

class AutoDecodeTests(unittest.IsolatedAsyncioTestCase):
    def test_detection(self):
        for text, expected, route in (
            ("01001000 01101001", "Hi", "automatic binary"),
            ("0100100001101001", "Hi", "automatic binary"),
            ("48 69", "Hi", "automatic hex"),
            ("48656c6c6f", "Hello", "automatic hex"),
            ("SGVsbG8=", "Hello", "automatic base64"),
            ("SGVsbG8", "Hello", "automatic base64"),
            ("Dave, SGVsbG8=", "Hello", "automatic base64"),
            ("8J-Riw", "👋", "automatic base64"),
            ("```hex\n48\n```", "H", "automatic hex"),
        ):
            result = auto_decode_text(text)
            self.assertEqual(result[0],route)
            self.assertIn(expected,result[1])
        for text in ("hello", "A320", "2026", "123456", "deadbeef", "Hello world",
                     "https://example.com", "my code is SGVsbG8=", "12 34",
                     "SGVsbG8==", "////", "a"*64, "01234567-89ab-cdef-0123-456789abcdef"):
            self.assertIsNone(auto_decode_text(text),text)

    async def test_address_only_auto_routing(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            b.cloud.enabled=False
            m=SimpleNamespace(content="SGVsbG8=",author=SimpleNamespace(id=22,bot=False,display_name="Adam",name="adamtheduke_"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live,patch.object(bot,"media_enabled",return_value=False):
                for text,answer,route in (("SGVsbG8=","Hello","automatic base64"),("48 69","Hi","automatic hex"),("01001000 01101001","Hi","automatic binary")):
                    m.content=text
                    await b.on_message(m)
                    self.assertIn(answer,b.deliver.call_args.args[2])
                    self.assertIn(route,b.monitor.last_answer((11,22)))
                    self.assertNotIn("Daddy",b.deliver.call_args.args[2])
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                before=b.deliver.call_count
                m.content="A320"
                await b.on_message(m)
                self.assertEqual(b.deliver.call_count,before)
                m.channel.id=12
                m.content="SGVsbG8="
                await b.on_message(m)
                self.assertEqual(b.deliver.call_count,before)
                ask.assert_not_awaited()
                live.assert_not_awaited()
