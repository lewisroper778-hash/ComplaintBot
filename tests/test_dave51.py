import asyncio
import base64
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
from adaptive import safe_memory, similarity, deep_requested, deep_allowed, group_context
from memory import ConversationMemory
from operations import AdminDashboard, backup_database, minecraft_status, varint, read_varint
from party51 import Party

class Memory51(unittest.TestCase):
    def test_notice_optout_migration_and_privacy(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"m.db"
            legacy=ConversationMemory(path);legacy.initialize()
            legacy.append((1,3),"old greeting","hi")
            m=ConversationMemory(path,automatic=True);m.initialize()
            k=(1,2)
            self.assertTrue(m.needs_notice(k))
            m.append(k,"hello","hi")
            self.assertEqual(m.count(k),0)
            self.assertTrue(m.enroll_after_notice(k))
            self.assertFalse(m.needs_notice(k))
            m.remember(k,"favourite_game","Minecraft")
            m.append(k,"I enjoyed flying to Iceland","nice")
            m.append(k,"I enjoyed flying to Iceland","nice")
            m.append(k,"my password is abc","don't share")
            self.assertEqual(m.count(k),1)
            self.assertIn("I enjoyed flying to Iceland",m.semantic_topics(k,"aircraft vacation"))
            self.assertEqual(m.semantic_topics((1,3),"aircraft vacation"),[])
            self.assertEqual(m.count((1,3)),1)
            with self.assertRaises(ValueError):m.remember(k,"interests","my password")
            m.set_profile(k,False)
            m=ConversationMemory(path,automatic=True);m.initialize()
            self.assertTrue(m.opted_out(k))
            self.assertFalse(m.needs_notice(k))
            self.assertFalse(m.enroll_after_notice(k))
            m.append(k,"hello","hi")
            self.assertEqual(m.count(k),1)
            self.assertEqual(m.recent(k,4),[])
            self.assertEqual(m.facts(k),{})
            self.assertEqual(m.forget(k),1)
            self.assertTrue(m.opted_out(k))
            m.set_profile(k,True)
            self.assertTrue(m.profile_enabled(k))
            self.assertFalse(m.opted_out(k))

    def test_quiz_and_backup(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"m.db";m=ConversationMemory(path,automatic=True);m.initialize()
            m.enroll_after_notice((1,9));m.quiz_point((1,9),"Lew");m.quiz_point((1,9),"Lew")
            self.assertEqual(m.quiz_leaderboard(1),[("Lew",2)])
            self.assertEqual(m.quiz_leaderboard(2),[])
            for _ in range(4):name=backup_database(path)
            self.assertEqual(len(list((path.parent/"backups").glob("*.sqlite"))),3)
            with sqlite3.connect(path.parent/"backups"/name) as db:
                self.assertEqual(db.execute("SELECT points FROM quiz_totals").fetchone()[0],2)
            m.forget((1,9))
            self.assertEqual(m.quiz_leaderboard(1),[])

class Adaptive51(unittest.TestCase):
    def test_modes_and_group_context(self):
        self.assertFalse(deep_requested("hello Dave","chat"))
        self.assertTrue(deep_requested("explain a technical problem","technical"))
        self.assertTrue(deep_requested("double-check that","chat"))
        self.assertTrue(deep_allowed(SimpleNamespace(_admitted=0),4096))
        self.assertFalse(deep_allowed(SimpleNamespace(_admitted=0),100))
        self.assertFalse(deep_allowed(SimpleNamespace(_admitted=1),4096))
        self.assertFalse(safe_memory("my email is test@example.org"))
        self.assertGreater(similarity("aeroplane vacation","plane holiday"),0.8)
        author=SimpleNamespace(id=1,display_name="Lew")
        other=SimpleNamespace(id=2,display_name="Leo")
        self.assertEqual(group_context(SimpleNamespace(author=author,mentions=[author,other],reference=None))["mentioned_members"],["Leo"])
    def test_party_scoped(self):
        p=Party()
        self.assertIn("rather",p.respond((1,2),"Dave would you rather"))
        self.assertIn("reveal",p.respond((1,2),"Dave start mystery"))
        self.assertEqual(p.respond((2,2),"Dave mystery reveal"),"No active mystery.")
        self.assertNotEqual(p.respond((1,3),"Dave mystery reveal"),"No active mystery.")
        self.assertIsNone(p.respond((1,2),"hi"))

class Operations51(unittest.IsolatedAsyncioTestCase):
    async def test_dashboard_auth(self):
        from aiohttp.test_utils import TestServer, TestClient
        from aiohttp import web
        b=SimpleNamespace(ai=None,started_at=0,chat_replies=1,chat_errors=0,checks=0,
              check_failures=0,deep_deferred=0,media=SimpleNamespace(lock=asyncio.Lock()),last_backup=None,
              memory=SimpleNamespace(automatic=True))
        with self.assertRaises(ValueError):AdminDashboard(b,"short")
        d=AdminDashboard(b,"x"*32);app=web.Application();app.router.add_get("/health",d.handle)
        async with TestClient(TestServer(app)) as client:
            result=await client.get("/health")
            self.assertEqual(result.status,401)
            headers={"Authorization":"Basic "+base64.b64encode(("dave:"+"x"*32).encode()).decode()}
            result=await client.get("/health",headers=headers)
            self.assertEqual(result.status,200)
            self.assertEqual((await result.json())["version"],"5.3.0")
            self.assertEqual(result.headers["Cache-Control"],"no-store")
    async def test_minecraft_mock_status(self):
        async def handler(reader,writer):
            try:
                size=await read_varint(reader);await reader.readexactly(size);await reader.readexactly(2)
                body=json.dumps({"players":{"online":2,"max":20,"sample":[{"name":"not returned"}]}}).encode()
                packet=b"\x00"+varint(len(body))+body
                writer.write(varint(len(packet))+packet);await writer.drain()
            finally:
                writer.close();await writer.wait_closed()
        server=await asyncio.start_server(handler,"127.0.0.1",0)
        try:
            self.assertEqual(await minecraft_status("127.0.0.1",server.sockets[0].getsockname()[1]),(2,20))
        finally:
            server.close();await server.wait_closed()

class Bot51(unittest.IsolatedAsyncioTestCase):
    async def test_notice_and_durable_optout(self):
        from contextlib import asynccontextmanager
        import bot
        @asynccontextmanager
        async def typing():yield
        with tempfile.TemporaryDirectory() as d:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(d)/"m.db",automatic=True)
            b.memory.initialize()
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            message=SimpleNamespace(author=SimpleNamespace(id=22,bot=False,display_name="Lew"),
                channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,
                reference=None,reply=AsyncMock(),content="Dave my favourite plane is A321")
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0):
                await b.on_message(message)
                self.assertIn("remember ordinary preferences",message.reply.call_args.args[0])
                self.assertEqual(b.memory.facts((11,22))["favourite_aircraft"],"A321")
                message.reply.reset_mock()
                b.memory.set_profile((11,22),False)
                message.content="Dave my favourite plane is B777"
                await b.on_message(message)
                self.assertFalse(b.memory.profile_enabled((11,22)))
                message.reply.assert_not_awaited()
                self.assertEqual(b.memory.facts((11,22)),{})
    async def test_banter_choice_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"m.db";m=ConversationMemory(path,automatic=True);m.initialize()
            k=(1,2);m.set_spontaneous(k,True)
            m=ConversationMemory(path,automatic=True);m.initialize()
            self.assertTrue(m.spontaneous_enabled(k))
            m.set_profile(k,False)
            self.assertFalse(m.spontaneous_enabled(k))

