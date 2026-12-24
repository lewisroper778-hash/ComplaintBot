import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cloud_client import FreeCloud, MODEL, prefer_cloud
from chat_policy import chat_policy
from media import video_frames, MediaError
from reply_format import discord_math
from social_links import social_preview
from test_free_cloud import Session, GOOD, ANSWER


class SpecialistTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = FreeCloud(key="test", quota_path=Path(folder.name)/"quota.db", daily_limit=10)
        self.client.enabled = True

    def test_routing(self):
        for question in ("Dave, compare and contrast algebra and geometry, with step-by-step examples",
                         "Dave, write a Python function to implement merge sort and explain the time complexity step by step"):
            self.assertTrue(prefer_cloud(question, chat_policy(question).intent), question)
        for question in ("Dave, compare and contrast the latest Python versions",
                         "Dave, compare algebra and geometry with sources",
                         "Dave, analyse my private maths homework"):
            self.assertFalse(prefer_cloud(question, chat_policy(question).intent), question)

    async def test_distinct_failure_and_cost_checks(self):
        for status, label in ((400, "invalid_request"), (404, "model_unavailable"), (503, "provider_unavailable")):
            self.assertIsNone(await self.client.answer(Session(status), GOOD))
            self.assertEqual(self.client.last_status, label)
            self.assertEqual(self.client.last_http, status)
        self.assertIsNone(await self.client.answer(Session(body={**ANSWER, "choices": [{"finish_reason": "length"}]}), GOOD))
        self.assertEqual(self.client.last_status, "truncated")
        self.assertEqual(self.client.quota_remaining(), 6)
        body = {**ANSWER, "usage": {"cost": "0.0000", "completion_tokens": 123}}
        self.assertTrue(await self.client.answer(Session(body=body), GOOD))
        self.assertEqual(self.client.last_status, "success")
        self.assertEqual(self.client.last_tokens, 123)
        self.assertIsNone(await self.client.answer(Session(body={**ANSWER, "usage": {}}), GOOD))
        self.assertEqual(self.client.last_status, "unverified_or_nonzero_cost")
        blocked = Session()
        self.assertIsNone(await self.client.answer(blocked, GOOD))
        self.assertFalse(blocked.calls)

    async def test_timeout(self):
        self.client.timeout = .01
        session = Session()
        async def slow(_):
            await asyncio.sleep(1)
            yield b"{}"
        session.response.iter_chunked = slow
        self.assertIsNone(await self.client.answer(session, GOOD))
        self.assertEqual(self.client.last_status, "timeout")

    async def test_multiple_video_frames_in_one_free_call(self):
        session = Session()
        frames = [(1., "a"), (2., "b"), (3., "c")]
        self.assertIsNone(await self.client.frames(session, frames))
        self.assertFalse(session.calls)
        self.assertTrue(await self.client.frames(session, frames, nonpersonal=True))
        content = session.calls[0][1]["json"]["messages"][-1]["content"]
        self.assertEqual(sum(part["type"] == "image_url" for part in content), 3)
        self.assertEqual(self.client.quota_remaining(), 9)

    def test_math_format(self):
        self.assertEqual(discord_math(r"Complexity is $O(n \log n)$ for $n$ elements."), "Complexity is O(n log n) for n elements.")


class LinkAndVideoTests(unittest.TestCase):
    def test_preview_requires_exact_matching_link(self):
        reel = "https://www.instagram.com/reel/ABC/"
        self.assertEqual(social_preview(reel, []), ("Instagram", None))
        embed = SimpleNamespace(url=reel, title="An example", description="A view of a plane")
        self.assertEqual(social_preview(reel+"?igsh=tracking", [embed]), ("Instagram", "An example\nA view of a plane"))
        self.assertEqual(social_preview("https://instagram.com.evil.test/reel/ABC/", [embed]), None)
        self.assertEqual(social_preview("https://instagram.com@evil.test/reel/ABC/", [embed]), None)
        self.assertEqual(social_preview("https://youtube.com/watch?v=other", [
            SimpleNamespace(url="https://youtube.com/watch?v=different", title="Wrong preview")]), ("YouTube", None))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg not installed")
    def test_real_silent_video_samples(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder)/"test.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=160x90:d=2",
                            "-an", "-c:v", "mpeg4", str(file)], check=True, timeout=15)
            frames = video_frames(file.read_bytes())
            self.assertEqual(len(frames), 3)
            self.assertTrue(all(encoded.startswith("/9j/") for _,encoded in frames))
        with self.assertRaises(MediaError):
            video_frames(b"not a video")


class RoutingIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_deep_before_auto_research_and_local_fallback(self):
        import bot
        from contextlib import asynccontextmanager
        from memory import ConversationMemory
        @asynccontextmanager
        async def typing():
            yield
        with tempfile.TemporaryDirectory() as folder:
            b = bot.DodgyDaveBot()
            b.memory = ConversationMemory(Path(folder)/"memory.db")
            b.memory.initialize()
            b.deliver = AsyncMock()
            b.process_commands = AsyncMock()
            b.cloud.enabled = True
            b.cloud_answer_for_message = AsyncMock(side_effect=["Cloud answer", None])
            channel = SimpleNamespace(id=11, typing=typing)
            def msg():
                return SimpleNamespace(content="Dave, compare and contrast algebra and geometry, with step-by-step examples",
                                       author=SimpleNamespace(id=22, bot=False, display_name="Lew", name="Lew"),
                                       channel=channel, webhook_id=None, reference=None, reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"ask_live",AsyncMock(return_value="Local answer")) as local, \
                 patch.object(bot,"research_answer",AsyncMock()) as research:
                await b.on_message(msg())
                self.assertIn("Cloud-assisted", b.deliver.call_args.args[2])
                await b.on_message(msg())
                self.assertEqual(b.deliver.call_args.args[2], "Local answer")
                local.assert_awaited_once()
                research.assert_not_awaited()
