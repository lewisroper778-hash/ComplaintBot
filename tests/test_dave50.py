import asyncio
import base64
import io
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from PIL import Image
from memory import ConversationMemory
from intelligence import SpontaneousBanter, check_requested, checked_answer
from media import SpeakerCapture, MediaGate, MediaError, prepare_image, MAX_PCM, MAX_IMAGE
from ollama_client import OllamaClient, InferenceSettings

class RecallTests(unittest.TestCase):
    def test_old_history_opt_in_scoping_and_deletion(self):
        with tempfile.TemporaryDirectory() as directory:
            m = ConversationMemory(Path(directory)/"memory.db")
            m.initialize()
            key = (1,2)
            m.append(key, "I visited Reykjavík last year", "nice")
            m.append((1,3), "Reykjavík secret", "nice")
            m.append((2,2), "Reykjavík other channel", "nice")
            m.append(key, "Reykjavík fake story", "nice")
            m.append(key, "I was joking", "okay")
            for i in range(220):
                m.append(key, f"ordinary conversation {i}", "okay")
            self.assertEqual(m.recall(key,"Reykjavík"), [])
            m.set_profile(key,True)
            self.assertEqual(m.recall(key,"Reykjavík"), ["I visited Reykjavík last year"])
            m.initialize() # non-destructive upgrade
            self.assertEqual(len(m.recall(key,"Reykjavík")),1)
            m.set_profile(key,False)
            self.assertEqual(m.recall(key,"Reykjavík"),[])
            m.set_profile(key,True)
            m.forget(key)
            self.assertEqual(m.recall(key,"Reykjavík"),[])

class IntelligenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_review(self):
        self.assertTrue(check_requested("Dave double-check that answer","chat"))
        self.assertFalse(check_requested("hello","chat",True))
        self.assertFalse(check_requested("x"*120,"reasoning",False))
        self.assertTrue(check_requested("x"*120,"reasoning",True))
        ask = AsyncMock(return_value="corrected")
        self.assertEqual(await checked_answer(ask,[{"content":"question"}],"draft"),"corrected")
        self.assertIn("draft",ask.call_args.args[0][-1]["content"])
    async def test_media_lock(self):
        gate=MediaGate()
        async with gate.session():
            with self.assertRaises(MediaError):
                async with gate.session():
                    pass
        self.assertEqual(gate.completed,1)
        with self.assertRaises(ValueError):
            async with gate.session():
                raise ValueError()
        self.assertFalse(gate.lock.locked())
        self.assertEqual(gate.failed,1)

class MediaTests(unittest.TestCase):
    def test_capture_only_actor_and_limit(self):
        c=SpeakerCapture(7)
        c.receive(SimpleNamespace(id=8),SimpleNamespace(pcm=b"x"*MAX_PCM))
        c.receive(None,SimpleNamespace(pcm=b"x"*MAX_PCM))
        with self.assertRaises(MediaError): c.wav()
        c.receive(SimpleNamespace(id=7),SimpleNamespace(pcm=b"\x00"*(MAX_PCM+100)))
        with wave.open(io.BytesIO(c.wav())) as w:
            self.assertEqual(w.getnframes(),48000*8)
            self.assertEqual(w.getnchannels(),2)
        self.assertEqual(len(c.pcm),MAX_PCM)
    def test_image_resizes_and_strips_metadata(self):
        out=io.BytesIO()
        Image.new("RGB",(1600,800)).save(out,format="PNG")
        encoded=prepare_image(out.getvalue())
        with Image.open(io.BytesIO(base64.b64decode(encoded))) as im:
            self.assertEqual(im.size,(768,384))
            self.assertEqual(im.format,"JPEG")
            self.assertFalse(im.getexif())
        for raw in (b"invalid", b"x"*(MAX_IMAGE+1)):
            with self.assertRaises(MediaError): prepare_image(raw)
    def test_spontaneous_consent_and_channel_cooldown(self):
        clock=[0]
        rng=SimpleNamespace(random=lambda:0,choice=lambda v:v[0])
        b=SpontaneousBanter(rng,lambda:clock[0])
        self.assertIsNone(b.respond((1,2),"we lost again"))
        b.set((1,2),True)
        b.set((1,3),True)
        self.assertIsNone(b.respond((1,2),"I am sad"))
        self.assertTrue(b.respond((1,2),"we lost again"))
        self.assertIsNone(b.respond((1,3),"we lost again"))
        clock[0]=601
        b.set((1,2),False)
        self.assertIsNone(b.respond((1,2),"we lost again"))
        self.assertTrue(b.respond((1,3),"we lost again"))

class VisionTests(unittest.IsolatedAsyncioTestCase):
    async def test_payload_and_slot_release(self):
        class Response:
            status=200
            async def json(self,**kwargs): return {"message":{"content":"A blue plane."}}
            async def __aenter__(self): return self
            async def __aexit__(self,*args): pass
        payloads=[]
        def post(url,json):
            payloads.append(json)
            return Response()
        ai=OllamaClient("http://local","text",InferenceSettings.from_env("text"))
        answer=await ai.describe_image(SimpleNamespace(post=post),"vision","encoded","what is it?")
        self.assertEqual(answer,"A blue plane.")
        self.assertEqual(payloads[0]["keep_alive"],0)
        self.assertEqual(payloads[0]["messages"][1]["images"],["encoded"])
        self.assertEqual(ai._admitted,0)
        self.assertFalse(ai._slots.locked())

class MediaConsentTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_commands_do_not_capture_or_read(self):
        from unittest.mock import patch
        import bot
        response=SimpleNamespace(send_message=AsyncMock(),defer=AsyncMock())
        interaction=SimpleNamespace(response=response,guild=SimpleNamespace(),channel_id=1)
        attachment=SimpleNamespace(read=AsyncMock(),size=1)
        with patch.dict("os.environ",{"DAVE_VISION_MODEL":"","DAVE_IMAGE_OCR":"false","DAVE_VOICE":"true","DAVE_TTS":"false"}):
            await bot.bot.tree.get_command("describe_image").callback(interaction,attachment)
            await bot.bot.tree.get_command("voice_listen").callback(interaction,False)
            await bot.bot.tree.get_command("say").callback(interaction,"test")
        self.assertEqual(response.send_message.await_count,3)
        response.defer.assert_not_awaited()
        attachment.read.assert_not_awaited()
