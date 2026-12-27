import io
import unittest
from unittest.mock import AsyncMock,patch
from types import SimpleNamespace
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
from brain import DaveIdentity,character_lore_topic
from personality import PersonalitySettings
from memory import ConversationMemory
from media import MediaGate
from ollama_client import InferenceError

class IdentityVisionTests(unittest.IsolatedAsyncioTestCase):
    def test_canon_and_idiom(self):
        identity=DaveIdentity()
        for q,topic in (
            ("I want to know what your husband looks like","harry_appearance"),
            ("Is this your husband Dave?","harry_photo_identity"),
            ("Dave are you a friend of dorothy","dorothy_identity"),
            ("What does friend of Dorothy mean?","dorothy_meaning")):
            self.assertEqual(character_lore_topic(q),topic)
            result=identity.reply(q,{},PersonalitySettings(),["Harry looks like some celebrity."])
            self.assertIsNotNone(result)
        self.assertIn("gay",identity.reply("Dave are you a friend of dorothy",{},PersonalitySettings()))
        self.assertIn("straight",DaveIdentity(orientation="straight").reply("are you a friend of Dorothy?",{},PersonalitySettings()))
        self.assertIsNone(character_lore_topic("Is Tom a friend of Dorothy?"))

    async def test_discord_regression(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.memory.append((11,22),"Is this Harry?","Harry looks like a celebrity.")
            b.process_commands=AsyncMock()
            b.deliver=AsyncMock()
            m=SimpleNamespace(content="Is this your husband Dave?",author=SimpleNamespace(id=22,bot=False,name="thomaswilk",display_name="Tom"),channel=SimpleNamespace(id=11,typing=typing),reference=None,webhook_id=None,attachments=[SimpleNamespace(filename="photo.jpg",read=AsyncMock())],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(m)
                self.assertIn("fictional",b.deliver.call_args.args[2].lower())
                m.attachments[0].read.assert_not_awaited()
                m.attachments=[]
                m.content="I want to know what your husband looks like"
                await b.on_message(m)
                self.assertIn("fictional",b.deliver.call_args.args[2].lower())
                m.content="Dave are you a friend of dorothy"
                await b.on_message(m)
                self.assertIn("gay",b.deliver.call_args.args[2].lower())
                ask.assert_not_awaited()
                live.assert_not_awaited()

    async def test_vision_failure_diagnosis(self):
        from media_commands import register
        class Tree:
            def command(self,**kwargs):
                return lambda func: SimpleNamespace(callback=func)
        ai=SimpleNamespace(describe_image=AsyncMock(side_effect=InferenceError("memory")),settings=SimpleNamespace(context=4096))
        b=SimpleNamespace(tree=Tree(),cloud=SimpleNamespace(enabled=False),ai=ai,media=MediaGate(),session=object())
        handlers=register(b,AsyncMock(),DaveIdentity(),11)
        i=SimpleNamespace(guild=object(),channel_id=11,response=SimpleNamespace(defer=AsyncMock(),send_message=AsyncMock()),followup=SimpleNamespace(send=AsyncMock()),_dave_media_model=None)
        buf=io.BytesIO();Image.new("RGB",(80,80),"white").save(buf,format="PNG")
        raw=buf.getvalue()
        a=SimpleNamespace(size=len(raw),filename="photo.png",read=AsyncMock(return_value=raw))
        with patch.dict("os.environ",{"DAVE_VISION_MODEL":"qwen3.5:2b","DAVE_IMAGE_OCR":"true"}),patch("media_commands.available_mib",return_value=8192),patch("media_commands.image_text",AsyncMock(return_value="")):
            await handlers["describe_image"](i,a,"What is this?",False)
            self.assertIn("Local vision was unavailable",i.followup.send.call_args.args[0])
            self.assertIn("failed to load",i.followup.send.call_args.args[0])
            self.assertIn("qwen3.5:2b",i._dave_media_model)
        with patch.dict("os.environ",{"DAVE_VISION_MODEL":"","DAVE_IMAGE_OCR":"true"}),patch("media_commands.available_mib",return_value=8192),patch("media_commands.image_text",AsyncMock(return_value="")):
            await handlers["describe_image"](i,a,"What is this?",False)
            self.assertIn("not configured",i.followup.send.call_args.args[0])
