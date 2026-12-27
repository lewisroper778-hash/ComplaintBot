import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from brain import song_requested
from memory import ConversationMemory

class SongTests(unittest.IsolatedAsyncioTestCase):
    def test_requests(self):
        for q in ("Dave sing", "Dave, sing me a song", "Can you sing for us?", "Dave, sing something", "Dave, play your song", "Dave sing a ballad"):
            self.assertTrue(song_requested(q),q)
        for q in ("What songs do you like?", "Sing praises", "Send me a selfie", "Here's a song"):
            self.assertFalse(song_requested(q),q)

    async def test_discord_audio_no_ai(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with tempfile.TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content="Dave sing me a song",author=SimpleNamespace(id=22,bot=False,name="adamtheduke_",display_name="Adam"),channel=SimpleNamespace(id=11,typing=typing),reference=None,webhook_id=None,attachments=[],reply=AsyncMock(return_value=SimpleNamespace(id=777)))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"COOLDOWN_SECONDS",0),patch.dict("os.environ",{"DAVE_SONG_PATH":"/data/Dave_Song.mp3"}),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(m)
                self.assertIn("original instrumental ballad",m.reply.call_args.args[0])
                self.assertEqual(m.reply.call_args.kwargs["file"].filename,"Dave_Empty_Sofa.mp3")
                self.assertIn("character song",b.monitor.last_answer((11,22)))
                self.assertEqual(b.memory.count((11,22)),0)
                ask.assert_not_awaited()
                live.assert_not_awaited()
            with patch.dict("os.environ",{"DAVE_SONG_PATH":"/nonexistent/song.mp3"}):
                self.assertEqual(bot.character_media("song"),(None,None))
