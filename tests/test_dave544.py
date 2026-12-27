"""Packaged character media, honest wave response and administrator overrides."""
import os
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image
from brain import wave_video_requested
from artwork_match import matches_artwork
from memory import ConversationMemory


class CharacterMedia544(unittest.TestCase):
    def test_direct_wave_questions(self):
        for text in ("Dave are you real?", "Are you actually human?", "Dave prove you're real",
                     "Dave, prove to me that you are real!", "Dave are you real or AI?",
                     "Can you wave at me?", "Send me a video of yourself waving",
                     "Show me Dave waving", "Dave send me your waving video",
                     "Can I see a video of you?", "Wave to everyone"):
            self.assertTrue(wave_video_requested(text), text)
        for text in ("Send me a video of Harry", "Dave send me a video of an aircraft",
                     "How do waves work?", "What is a real number?",
                     "Prove that 2+2=4", "Are you real estate agents?",
                     "Send me your selfie", "What is your favourite film?",
                     "Dave are you real and what is my name?"):
            self.assertFalse(wave_video_requested(text), text)

    def test_bundled_file_format_size_and_overrides(self):
        import bot
        with patch.dict(os.environ, {"DAVE_SELFIE_PATH": "", "DAVE_PRESENT_PATH": "", "DAVE_WAVE_VIDEO_PATH": ""}):
            with patch.object(bot, "Path", wraps=Path):
                # The packaged assets must actually exist, independent of live /data.
                for kind, filename in (("selfie", "Dave_Selfie.jpg"),
                                       ("present", "Dave_Christmas_Present.jpg"),
                                       ("wave", "Dave_Wave.mp4")):
                    path = bot.CHARACTER_MEDIA_DIR / filename
                    self.assertTrue(path.is_file())
                    self.assertGreater(path.stat().st_size, 0)
                    self.assertLessEqual(path.stat().st_size, 8 * 1024 * 1024)
                    if kind == "wave":
                        with path.open("rb") as f:
                            self.assertEqual(f.read(8)[4:], b"ftyp")
                    else:
                        with Image.open(path) as im:
                            im.verify()
                        self.assertTrue(matches_artwork(path.read_bytes()), filename)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "override.mp4"
            p.write_bytes(b"custom")
            with patch.dict(os.environ, {"DAVE_WAVE_VIDEO_PATH": str(p)}):
                self.assertEqual(bot.character_media("wave"), (p, "Dave_Wave.mp4"))
            with patch.dict(os.environ, {"DAVE_WAVE_VIDEO_PATH": str(p) + ".missing"}):
                self.assertEqual(bot.character_media("wave"), (None, None))
            with p.open("wb") as f:
                f.truncate(8 * 1024 * 1024 + 1)
            with patch.dict(os.environ, {"DAVE_WAVE_VIDEO_PATH": str(p)}):
                self.assertEqual(bot.character_media("wave"), (None, None))

    def test_defaults_fall_back_only_to_packaged_assets(self):
        import bot
        with tempfile.TemporaryDirectory() as d:
            dirpath = Path(d)
            default = dirpath / "Dave_Wave.mp4"
            custom = dirpath / "bundle"
            custom.mkdir()
            packaged = custom / "Dave_Wave.mp4"
            packaged.write_bytes(b"approved")
            entry = ("DAVE_WAVE_VIDEO_PATH", str(default), "Dave_Wave.mp4", {".mp4"}, "Dave_Wave")
            with patch.dict(bot._CHARACTER_MEDIA, {"wave": entry}), patch.object(bot, "CHARACTER_MEDIA_DIR", custom):
                with patch.dict(os.environ, {"DAVE_WAVE_VIDEO_PATH": ""}):
                    self.assertEqual(bot.character_media("wave"), (packaged, "Dave_Wave.mp4"))
                    default.write_bytes(b"local")
                    self.assertEqual(bot.character_media("wave"), (default, "Dave_Wave.mp4"))
                default.unlink()
                with patch.dict(os.environ, {"DAVE_WAVE_VIDEO_PATH": str(default)}):
                    self.assertEqual(bot.character_media("wave"), (packaged, "Dave_Wave.mp4"))


class DiscordWave544(unittest.IsolatedAsyncioTestCase):
    async def test_wave_attaches_video_and_discloses_fiction_without_inference(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            instance = bot.DodgyDaveBot()
            instance.photo_rotation.shuffle = lambda items: items.reverse()
            instance.memory = ConversationMemory(Path(folder) / "memory.db", automatic=True)
            instance.memory.initialize()
            instance.process_commands = AsyncMock()
            instance.deliver = AsyncMock()
            def msg(q):
                return SimpleNamespace(author=SimpleNamespace(id=22,bot=False,display_name="Lew"),
                                       channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,content=q,
                                       reference=None,attachments=[],reply=AsyncMock(return_value=SimpleNamespace(id=777)))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"ADDRESS_ONLY",False), patch.object(bot,"ask_live",AsyncMock()) as ai, \
                 patch.dict(os.environ, {"DAVE_WAVE_VIDEO_PATH": "", "DAVE_SELFIE_PATH": "", "DAVE_PRESENT_PATH": ""}):
                for q, filename in (("Dave, are you real?", "Dave_Wave.mp4"),
                                    ("Dave, send me a selfie", "Dave_Selfie.jpg"),
                                    ("Dave, show me what Harry got you for Christmas", "Dave_Christmas_Present.jpg")):
                    message = msg(q)
                    await instance.on_message(message)
                    message.reply.assert_awaited_once()
                    self.assertEqual(message.reply.call_args.kwargs["file"].filename, filename)
                    if filename.endswith(".mp4"):
                        response = message.reply.call_args.args[0]
                        self.assertIn("not a human", response)
                        self.assertIn("AI-generated", response)
                ai.assert_not_awaited()
                instance.deliver.assert_not_awaited()
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"ADDRESS_ONLY",False), patch.dict(os.environ, {"DAVE_WAVE_VIDEO_PATH": "/nonexistent/dave.mp4"}):
                message = msg("Dave, wave at me")
                await instance.on_message(message)
                message.reply.assert_not_awaited()
                self.assertIn("isn't installed", instance.deliver.call_args.args[2])
                self.assertIn("not a human", instance.deliver.call_args.args[2])


if __name__ == "__main__":
    unittest.main()

