"""Tests for the second 5.4.0 release pass: scoped data, bounded workers and free requests."""
import asyncio
import io
import shutil
import socket
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from cloud_client import FreeCloud, prefer_cloud, public_question, OpenRouterFreeProvider
from test_free_cloud import GOOD, Session, ANSWER
from runtime_guard import RuntimeMonitor, arithmetic_discrepancies, code_check, project_request, route_question, paused_topic, attachment_guidance
from public_web import validate_url, public_ip, extract_text, fetch_public_text, WebError, PinnedResolver
from media import document_text, speech_wav, MediaError
from memory import ConversationMemory
from ollama_client import OllamaClient, DEFAULT_MODEL, InferenceSettings
from test_nemotron_q8 import ResidencySession
from personality import withdrawn_preference


class CloudExpansion(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = FreeCloud(key="fake", quota_path=Path(folder.name)/"quota.db")
        self.client.enabled = True
    async def test_scoped_cache_and_clear(self):
        a, b = (11, 1), (11, 2)
        session = Session()
        self.assertTrue(await self.client.answer(session, GOOD, scope=a))
        self.assertTrue(await self.client.answer(session, GOOD, scope=a))
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(self.client.quota_remaining(), 49)
        self.assertTrue(await self.client.answer(session, GOOD, scope=b))
        self.client.clear_scope(a)
        self.assertTrue(await self.client.answer(session, GOOD, scope=a))
        self.assertEqual(len(session.calls), 3)
        self.assertEqual(self.client.cache_hits, 1)
        self.assertTrue(await self.client.answer(session, GOOD))
        self.assertEqual(len(session.calls), 4)
    async def test_transient_breaker(self):
        session = Session(503)
        self.assertIsNone(await self.client.answer(session, GOOD))
        self.assertIsNone(await self.client.answer(session, GOOD))
        self.assertIsNone(await self.client.answer(session, GOOD))
        self.assertEqual(len(session.calls), 2)
        self.assertEqual(self.client.skipped["cooldown"], 1)
    async def test_cost_safety_survives_restart(self):
        original = Session(body={**ANSWER, "usage":{"cost":.001}})
        self.assertIsNone(await self.client.answer(original, GOOD))
        reloaded=FreeCloud(key="fake",quota_path=self.client.path)
        reloaded.enabled=True
        session=Session()
        self.assertIsNone(await reloaded.answer(session, GOOD))
        self.assertEqual(reloaded.last_status,"cost_safety_locked")
        self.assertFalse(session.calls)

    def test_routing_conservative(self):
        self.assertTrue(prefer_cloud("Dave, can you explain to me how merge sort works in Python please", "technical"))
        self.assertTrue(prefer_cloud("Dave, implement binary search and explain time complexity", "factual"))
        for q in ["Dave, explain my private project in Python", "Dave, explain Python to Alice",
                  "Dave, debug the code with password ABC", "Dave, compare Python with latest JavaScript releases",
                  "Dave, explain the code at https://example.org"]:
            self.assertFalse(prefer_cloud(q,"technical"), q)
        self.assertTrue(OpenRouterFreeProvider.verified_free(ANSWER))
        self.assertFalse(OpenRouterFreeProvider.verified_free({**ANSWER,"usage":{"cost":0,"is_byok":True}}))


class DiagnosticsTests(unittest.TestCase):
    def test_scope_and_aggregate(self):
        mon = RuntimeMonitor()
        mon.record((1,2), "free cloud", "model", 10)
        mon.record((1,3), "local", "local model", 20)
        self.assertIn("free cloud", mon.last_answer((1,2)))
        self.assertNotIn("free cloud", mon.last_answer((1,3)))
        self.assertIn("No recent", mon.last_answer((2,2)))
        self.assertEqual(mon.snapshot()["average_answer_latency_seconds"], 15)
        mon.clear((1,2))
        self.assertIn("No recent", mon.last_answer((1,2)))
        self.assertTrue(route_question("Dave, which model answered that?"))
        self.assertFalse(route_question("which model aeroplane is that?"))
    def test_numeric_checks_and_no_execution(self):
        self.assertEqual(len(arithmetic_discrepancies("4 * 3 = 11\n1 / 3 = 0.33\n4 * 3 = 12")),1)
        self.assertFalse(arithmetic_discrepancies("Incorrect: 4 * 3 = 11\n```python\n4 * 3 = 11\n```"))
        self.assertEqual(code_check("```python\ndef f(:\n```"),1)
        self.assertEqual(code_check("```python\nraise RuntimeError('not executed')\n```"),0)
    def test_followups_pause_and_direct_attachments(self):
        from chat_policy import chat_policy, followup
        for q in ("Dave, explain the second point", "Dave, can you expand on that?", "why did you say that", "show me the working"):
            self.assertTrue(followup(q),q)
            self.assertTrue(chat_policy(q).use_history,q)
        self.assertEqual(paused_topic("Dave, let's come back to this later", "Dave, explain sorting algorithms"), ("paused explain sorting algorithms","explain sorting algorithms"))
        self.assertIsNone(paused_topic("Dave, let's come back to this later", "My password is xyz"))
        self.assertIn("/describe_image",attachment_guidance([SimpleNamespace(filename="photo.png")]))
        self.assertIn("/read_document",attachment_guidance([SimpleNamespace(filename="report.pdf")]))

    def test_preferences(self):
        profile={"favourite_game":"Fortnite"}
        self.assertEqual(withdrawn_preference("Dave, my favourite game is no longer Fortnite",profile),"favourite_game")
        self.assertIsNone(withdrawn_preference("My favourite game is no longer Minecraft",profile))
    def test_projects_persist_and_opt_out(self):
        self.assertEqual(project_request("Dave, save project Dave: fix routing"),("save","Dave","fix routing"))
        self.assertIsNone(project_request("Dave, save project private: password abc"))
        with tempfile.TemporaryDirectory() as folder:
            db=Path(folder)/"m.db"
            memory=ConversationMemory(db,automatic=True);memory.initialize()
            memory.set_profile((1,2),True)
            memory.set_profile((1,3),True)
            self.assertTrue(memory.save_episode((1,2),"project:Dave","fix routing"))
            restarted=ConversationMemory(db,automatic=True);restarted.initialize()
            self.assertEqual(restarted.episodes((1,2))[0][:2],("project:dave","fix routing"))
            self.assertEqual(restarted.episodes((1,3)),[])
            restarted.forget((1,2))
            self.assertFalse(restarted.episodes((1,2)))
            self.assertFalse(restarted.save_episode((1,2),"project:Dave","new task"))


class WebAndWorkerTests(unittest.IsolatedAsyncioTestCase):
    def test_url_and_ip_safety(self):
        for url in ("http://example.com", "https://127.0.0.1/a","https://[::1]/a",
                    "https://a.local/x", "https://example.org:8443/a",
                    "https://foo@example.com/a", "https://example.org/a?token=secret",
                    "https://example.org/admin/x"):
            with self.assertRaises(WebError, msg=url): validate_url(url)
        self.assertEqual(validate_url("https://example.org/article"),"example.org")
        for address in ["127.0.0.1","169.254.169.254","10.0.0.1","::ffff:192.168.0.1","224.0.0.1","::1"]:
            self.assertFalse(public_ip(address),address)
        self.assertTrue(public_ip("8.8.8.8"))
        self.assertEqual(extract_text(b"<script>steal</script><p>Article</p><nav>nav</nav>","text/html"),"Article")
    async def test_private_dns_never_connects(self):
        fake=[(socket.AF_INET,socket.SOCK_STREAM,0,"",("10.1.2.3",443))]
        with patch.object(asyncio.get_running_loop(),"getaddrinfo",return_value=fake):
            with self.assertRaises(WebError):
                await fetch_public_text("https://example.org/path")
    async def test_pinned_resolver(self):
        resolver=PinnedResolver("example.org",[(socket.AF_INET,"8.8.8.8")])
        self.assertEqual((await resolver.resolve("example.org",443))[0]["host"],"8.8.8.8")
        with self.assertRaises(OSError):
            await resolver.resolve("different.org",443)
    async def test_local_documents(self):
        self.assertEqual(await document_text(b"hello world","file.txt"),"hello world")
        self.assertEqual(await document_text(b"caption example","file.srt"),"caption example")
        with self.assertRaises(MediaError): await document_text(b"\x00\x01","file.txt")
        with self.assertRaises(MediaError): await document_text(b"hello","file.zip")

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler required")
    async def test_pdf_with_real_poppler(self):
        stream=b"BT /F1 12 Tf 72 720 Td (Accessible PDF fixture) Tj ET"
        objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                 b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
                 b"<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"\nendstream",
                 b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
        raw=bytearray(b"%PDF-1.4\n");offsets=[]
        for i, obj in enumerate(objects,1):
            offsets.append(len(raw));raw.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
        start=len(raw);raw.extend(b"xref\n0 6\n0000000000 65535 f \n")
        for offset in offsets:raw.extend(f"{offset:010d} 00000 n \n".encode())
        raw.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
        self.assertIn("Accessible PDF fixture",await document_text(bytes(raw),"fixture.pdf"))
        with self.assertRaises(MediaError):
            await document_text(b"not a PDF","bad.pdf")

    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg required")
    async def test_silent_wav_format_decode(self):
        data=io.BytesIO()
        with wave.open(data,"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b"\0"*16000)
        converted=await speech_wav(data.getvalue(),"input.wav")
        self.assertTrue(converted.startswith(b"RIFF"))


class ResourceGuard(unittest.IsolatedAsyncioTestCase):
    async def test_no_cold_start_under_memory_pressure(self):
        ai=OllamaClient("http://ollama", DEFAULT_MODEL, InferenceSettings(keep_alive="-1"))
        session=ResidencySession()
        self.assertFalse(await ai.restore_if_idle(session,min_available=5500,headroom=1600))
        self.assertEqual(ai.residency,"unloaded_low_memory")
        self.assertFalse(session.requests)
        session=ResidencySession([{"name":DEFAULT_MODEL}])
        await ai.restore_if_idle(session,min_available=5500,headroom=1600)
        self.assertEqual(ai.residency,"loaded")
        self.assertFalse(session.requests)

class DiscordReleaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_private_commands_registered_and_local_document(self):
        import bot
        from unittest.mock import AsyncMock
        from media import MediaGate
        tree=bot.bot.tree
        for name in ("project","lastanswer","read_document","analyse_transcript","summarise_page","transcribe_audio"):
            self.assertIsNotNone(tree.get_command(name),name)
        response=SimpleNamespace(send_message=AsyncMock(),defer=AsyncMock())
        followup=SimpleNamespace(send=AsyncMock())
        interaction=SimpleNamespace(guild=SimpleNamespace(),channel_id=11,user=SimpleNamespace(id=1),
                                    response=response,followup=followup)
        attachment=SimpleNamespace(filename="example.txt",size=13,read=AsyncMock(return_value=b"Sample report"))
        ai=SimpleNamespace(settings=SimpleNamespace(context=4096),chat=AsyncMock(return_value="Local summary"))
        with patch.object(bot.bot,"ai",ai),patch.object(bot.bot,"session",object()),patch.object(bot.bot,"media",MediaGate()), \
             patch("media_commands.available_mib",return_value=4096),patch.object(bot.bot.cloud,"answer",AsyncMock()) as cloud:
            await tree.get_command("read_document").callback(interaction,attachment)
            self.assertIn("Local summary",followup.send.call_args.args[0])
            self.assertIn("Sample report",ai.chat.call_args.args[1][-1]["content"])
            cloud.assert_not_awaited()
    async def test_project_and_route_are_user_scoped(self):
        import bot
        from unittest.mock import AsyncMock
        from discord.app_commands import Choice
        with tempfile.TemporaryDirectory() as folder:
            memory=ConversationMemory(Path(folder)/"m.db",automatic=True);memory.initialize()
            memory.set_profile((11,1),True);memory.set_profile((11,2),True)
            monitor=RuntimeMonitor();monitor.record((11,1),"local","model",1)
            def interaction(uid):
                return SimpleNamespace(channel_id=11,user=SimpleNamespace(id=uid),
                    response=SimpleNamespace(send_message=AsyncMock(),defer=AsyncMock()),
                    followup=SimpleNamespace(send=AsyncMock()))
            first,second=interaction(1),interaction(2)
            with patch.object(bot.bot,"memory",memory),patch.object(bot.bot,"monitor",monitor):
                callback=bot.bot.tree.get_command("project").callback
                await callback(first,Choice(name="Save",value="save"),"Test","Do work")
                self.assertIn("Project saved",first.followup.send.call_args.args[0])
                await callback(second,Choice(name="List",value="list"))
                self.assertIn("No ongoing projects",second.followup.send.call_args.args[0])
                await bot.bot.tree.get_command("lastanswer").callback(second)
                self.assertIn("No recent",second.response.send_message.call_args.args[0])
