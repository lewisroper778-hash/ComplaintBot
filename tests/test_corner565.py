import unittest
from unittest.mock import patch, AsyncMock
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
from brain import corner_photo_requested
from artwork_match import matches_artwork
from memory import ConversationMemory

class CornerPhotoTests(unittest.IsolatedAsyncioTestCase):
    def test_specific_requests_and_artwork(self):
        import bot
        for q in ("Dave, show me your corner photo", "Dave send us your prostitution service photo", "Can you show me your street corner comedy photo?"):
            self.assertTrue(corner_photo_requested(q),q)
        for q in ("Dave, do you offer prostitution?", "How much is your service?", "send me a selfie", "send me explicit photos"):
            self.assertFalse(corner_photo_requested(q),q)
        path=bot.CHARACTER_MEDIA_DIR/"Dave_Corner_Comedy.jpg"
        with Image.open(path) as im:
            im.verify()
        self.assertTrue(matches_artwork(path.read_bytes()))

    async def test_discord_comedy_photo(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content="Dave, show me your corner photo",author=SimpleNamespace(id=22,bot=False,name="adamtheduke_",display_name="Adam"),channel=SimpleNamespace(id=11,typing=typing),reference=None,webhook_id=None,attachments=[],reply=AsyncMock(return_value=SimpleNamespace(id=777)))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"COOLDOWN_SECONDS",0),patch.dict("os.environ",{"DAVE_CORNER_PHOTO_PATH":"/data/Dave_Corner_Comedy.jpg"}),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(m)
                self.assertIn("not a real service",m.reply.call_args.args[0])
                self.assertEqual(m.reply.call_args.kwargs["file"].filename,"Dave_Corner_Comedy.jpg")
                self.assertEqual(b.selfie_index,0)
                self.assertEqual(b.memory.count((11,22)),0)
                ask.assert_not_awaited()
                live.assert_not_awaited()
