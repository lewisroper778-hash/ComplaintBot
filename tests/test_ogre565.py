import unittest
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
from brain import ogre_gag_requested
from memory import ConversationMemory

class OgreTests(unittest.IsolatedAsyncioTestCase):
    def test_variants(self):
        for phrase in (
            "Dave, is Shrek love? Is Shrek life?",
            "SHREK IS LOVE. SHREK IS LIFE!",
            "shrekisloveshrekislife",
            "shrek is love and life",
            "shrek’s love, shrek’s life",
            "Shreck iz love, Shreck iz life",
            "is Shrek love and life?",
            "shrek is life and shrek is love",
        ):
            self.assertTrue(ogre_gag_requested(phrase), phrase)
        for phrase in (
            "Do you like Shrek?", "Shrek is love", "Shrek is life",
            "Remember Shrek is love Shrek is life",
            "translate Shrek is love Shrek is life",
            "Shrek and Fiona love their life",
        ):
            self.assertFalse(ogre_gag_requested(phrase), phrase)

    async def test_exact_reply_and_human_reply_gate(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b = bot.DodgyDaveBot()
            b._connection.user = SimpleNamespace(id=999)
            b.memory = ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.process_commands = AsyncMock()
            m = SimpleNamespace(content="SHREK IS LOVE SHREK IS LIFE", author=SimpleNamespace(id=22,bot=False,name="adamtheduke_",display_name="Adam"),channel=SimpleNamespace(id=11,typing=typing),reference=None,webhook_id=None,attachments=[],reply=AsyncMock(return_value=SimpleNamespace(id=777)))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",60),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                for phrase in ("SHREK IS LOVE SHREK IS LIFE", "Dave, is Shrek love? Is Shrek life?"):
                    m.content=phrase
                    await b.on_message(m)
                    self.assertEqual(m.reply.call_args.args[0],"It’s all ogre now 😉")
                self.assertIn("ogre gag",b.monitor.last_answer((11,22)))
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                m.reference=SimpleNamespace(message_id=456)
                b.resolve_reply=AsyncMock(return_value=SimpleNamespace(id=456,author=SimpleNamespace(id=23)))
                m.content="Shrek is love Shrek is life"
                before=m.reply.call_count
                await b.on_message(m)
                self.assertEqual(m.reply.call_count,before)
                ask.assert_not_awaited()
                live.assert_not_awaited()
