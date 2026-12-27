import unittest
from unittest.mock import patch, AsyncMock
from tempfile import TemporaryDirectory
from pathlib import Path
from contextlib import asynccontextmanager
from types import SimpleNamespace
from PIL import Image
from brain import selfie_requested
from artwork_match import matches_artwork
from memory import ConversationMemory

class SelfieRotationTests(unittest.IsolatedAsyncioTestCase):
    def test_gallery_and_artwork(self):
        import bot
        with patch.dict("os.environ",{"DAVE_SELFIE_PATH":"/data/Dave_Selfie.png"}):
            candidates=bot.gallery_candidates("selfie")
            self.assertEqual(len(candidates),9)
            rotation=bot.PhotoRotation()
            names=[rotation.select("selfie",candidates)[1] for _ in range(18)]
            self.assertEqual(len(set(names[:9])),9)
            self.assertEqual(len(set(names[9:])),9)
            self.assertNotEqual(names[8],names[9])
        for name in ("Dave_Selfie_Street.jpg","Dave_Selfie_Airport.jpg"):
            path=bot.CHARACTER_MEDIA_DIR/name
            with Image.open(path) as im:
                im.verify()
            self.assertTrue(matches_artwork(path.read_bytes()))
        self.assertTrue(selfie_requested("Dave, send me another selfie"))
        self.assertTrue(selfie_requested("Dave, show me a different picture of you"))
        self.assertFalse(selfie_requested("Dave, send me another nude selfie"))
        self.assertFalse(selfie_requested("Send me another photo of Harry"))

    async def test_discord_rotation(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            userphoto=Path(folder)/"selfie.png"
            Image.new("RGB",(32,32),"red").save(userphoto)
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.process_commands=AsyncMock()
            names=[]
            async def reply(*args,**kwargs):
                names.append(kwargs["file"].filename)
                return SimpleNamespace(id=len(names))
            m=SimpleNamespace(content="Dave, send me a selfie",author=SimpleNamespace(id=22,bot=False,display_name="Lew",name="lew"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock(side_effect=reply))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.dict("os.environ",{"DAVE_SELFIE_PATH":str(userphoto)}):
                for q in ("Dave, send me a selfie","Dave, send me another selfie","Dave, send me a selfie","Dave, send me a selfie"):
                    m.content=q
                    await b.on_message(m)
                self.assertEqual(len(set(names)),4)
                self.assertTrue(set(names) <= {name for _,name in bot.gallery_candidates("selfie")})
                ask.assert_not_awaited()
