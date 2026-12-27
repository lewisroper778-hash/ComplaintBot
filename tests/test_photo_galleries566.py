import unittest
from unittest.mock import AsyncMock,patch
from types import SimpleNamespace
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
from brain import couples_photo_requested,selfie_requested
from photo_gallery import EXTRA_SELFIES,COUPLES,PhotoRotation
from memory import ConversationMemory
from artwork_match import matches_artwork

class PhotoGalleryTests(unittest.IsolatedAsyncioTestCase):
    def test_request_scope(self):
        for question in (
            "Dave, show me you and your husband together",
            "Have you got a picture of you and Harry together?",
            "Show us a couples photo.",
            "Dave can you send us another photo of Harry and you?",
            "Dave, can we see a selfie of Dave and Harry?",
            "Dave, show me a picture of you & Harry",
            "Dave, send me a new couples picture",
        ):
            self.assertTrue(couples_photo_requested(question),question)
            self.assertFalse(selfie_requested(question),question)
        for question in (
            "Dave tell me about you and Harry",
            "Dave send a photo of Tom and Harry",
            "Dave, show me a naked photo of you and Harry",
            "Dave, what does your husband look like",
            "Dave show me your selfie",
            "Translate photo of you and Harry",
        ):
            self.assertFalse(couples_photo_requested(question),question)

    def test_assets_and_independent_rotation(self):
        import bot
        with patch.dict("os.environ",{"DAVE_SELFIE_PATH":"/data/Dave_Selfie.png"}):
            solo=bot.gallery_candidates("selfie")
            couples=bot.gallery_candidates("couples")
        self.assertEqual(len(solo),9)
        self.assertEqual(len(couples),2)
        self.assertTrue(set(solo).isdisjoint(couples))
        for path,name in solo+couples:
            with Image.open(path) as im: im.verify()
        for name in EXTRA_SELFIES[2:]:
            self.assertTrue(matches_artwork((bot.CHARACTER_MEDIA_DIR/name).read_bytes()),name)
        r=PhotoRotation(shuffle=lambda x:None)
        solo_names=[]
        couple_names=[]
        for _ in range(27):
            solo_names.append(r.select("selfie",solo)[1])
            couple_names.append(r.select("couples",couples)[1])
        for start in (0,9,18):
            self.assertEqual(len(set(solo_names[start:start+9])),9)
        for answers in (solo_names,couple_names):
            self.assertTrue(all(a!=b for a,b in zip(answers,answers[1:])))
        self.assertEqual(r.select("couples",()),(None,None))

    async def test_discord_no_inference_and_no_repeat(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.process_commands=AsyncMock()
            names=[]
            captions=[]
            async def reply(*args,**kwargs):
                names.append(kwargs["file"].filename)
                captions.append(args[0])
                return SimpleNamespace(id=len(names))
            m=SimpleNamespace(content="Dave, show me a photo of you and Harry",author=SimpleNamespace(id=22,bot=False,display_name="Lew",name="lew"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock(side_effect=reply))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",60),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                for text in ("Dave, show me a photo of you and Harry","Dave, send me a selfie","Dave, send us another picture of you and your husband","Dave, send me another selfie","Dave, show me a couples photo"):
                    m.content=text
                    await b.on_message(m)
                self.assertEqual(len(names),5)
                self.assertTrue(all(names[i] in COUPLES for i in (0,2,4)))
                self.assertNotEqual(names[0],names[2])
                self.assertNotEqual(names[2],names[4])
                self.assertNotEqual(names[1],names[3])
                self.assertTrue(all("fictional couples" in captions[i] for i in (0,2,4)))
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.selfie_index,2)
                self.assertIn("character couples photo",b.monitor.last_answer((11,22)))
                ask.assert_not_awaited()
                live.assert_not_awaited()
