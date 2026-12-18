import asyncio
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from companion import utility, companion_instruction, reminder_text, natural_reminder, natural_episode
from memory import ConversationMemory
from chat_policy import chat_policy
from personality import tone_instruction, PersonalitySettings
from research import (Source, render_structured, research_schema, research_response,
                      ResearchClient, ResearchSettings, UNAVAILABLE)
from ollama_client import OllamaClient, InferenceSettings
from test_ollama_client import Session, Response

Q = "Why do flight times differ depending on the direction of travel?"
S = Source("Winds","https://example.org/winds",
           "Headwinds reduce ground speed. Tailwinds increase ground speed.", "web")


class CompanionTests(unittest.TestCase):
    def test_utilities_and_dst(self):
        winter = datetime(2026,12,18,12,tzinfo=timezone.utc)
        summer = datetime(2026,7,18,12,tzinfo=timezone.utc)
        self.assertIn("12:00 GMT", utility("time in London", winter))
        self.assertIn("13:00 BST", utility("what time is it in the UK?", summer))
        self.assertIn("07:00", utility("time in New York", winter))
        self.assertIn("1.852", utility("convert 1 knots to km/h"))
        self.assertIn("32", utility("convert 0 c to f"))
        self.assertIn("**2 days**", utility("days until 2026-12-20", winter))
        self.assertIn("20 December", utility("add 2 days to 2026-12-18"))
        self.assertIn("isn't valid", utility("days between 2026-02-30 and 2026-03-01"))
        self.assertIsNone(utility("convert 5 kg to miles"))
        self.assertIsNone(utility("convert 100 km to miles and tell me a story"))

    def test_tone_and_greeting(self):
        self.assertEqual(chat_policy("how are you?").intent, "chat")
        self.assertIn("no jokes", companion_instruction("I've had a shit day", {"mode":"banter"}, []))
        self.assertIn("Celebrate", companion_instruction("I finally won", {}, []))
        self.assertIn("practical", companion_instruction("help with my NAS", {"mode":"technical"}, []))
        self.assertIn("No teasing", tone_instruction("mate", {"banter":"no","mode":"banter"}, PersonalitySettings()))

    def test_explicit_natural_actions(self):
        self.assertEqual(natural_reminder("Dave, remind me in 2 hours to check the server"), (120, "check the server"))
        self.assertIsNone(natural_reminder("She said remind me in 2 hours to check the server"))
        self.assertIsNone(natural_reminder("Could you remember I like gaming?"))
        self.assertEqual(natural_episode("remember event: flight sim = passed my landing"), ("flight sim", "passed my landing"))
        self.assertIsNone(natural_episode("I passed my landing"))
        with self.assertRaises(ValueError):
            natural_reminder("remind me in 40 days to check the server")

    def test_reminder_validation(self):
        for bad in ("@everyone hi", "password 123", "https://example.org", ""):
            with self.assertRaises(ValueError):
                reminder_text(bad)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "memory.db"
        self.m = ConversationMemory(self.path)
        self.m.initialize()
        self.key = (1,2)

    def test_episode_consent_correction_scope_and_restart(self):
        self.m.append(self.key, "hello", "hi")
        self.assertFalse(self.m.save_episode(self.key,"flight sim","Passed landing practice"))
        self.m.set_profile(self.key,True)
        self.assertTrue(self.m.save_episode(self.key,"flight sim","Passed landing practice"))
        self.assertTrue(self.m.save_episode(self.key,"FLIGHT SIM","Passed A321 landing practice"))
        self.assertEqual(len(self.m.episodes(self.key)),1)
        self.assertEqual(self.m.episodes((1,3)),[])
        self.assertEqual(self.m.episodes((3,2)),[])
        self.assertIn("A321",self.m.relevant_episodes(self.key,"flight sim")[0]["detail"])
        self.assertFalse(self.m.relevant_episodes(self.key,"cooking recipes"))
        other=ConversationMemory(self.path)
        other.initialize()
        self.assertEqual(other.count(self.key),1)
        self.assertEqual(len(other.episodes(self.key)),1)
        other.set_profile(self.key,False)
        self.assertEqual(other.episodes(self.key),[])
        self.assertEqual(other.count(self.key),1)

    def test_reminder_scope_persistence_and_claim(self):
        rid=self.m.add_reminder(self.key,"check the oven",100)
        other=ConversationMemory(self.path)
        other.initialize()
        self.assertEqual(other.reminders((1,3)),[])
        self.assertFalse(other.cancel_reminder((1,3),rid))
        self.assertEqual(other.due_reminders(99),[])
        self.assertEqual(other.due_reminders(100),[(rid,"1","2")])
        self.assertEqual(other.claim_reminder(self.key,rid),"check the oven")
        self.assertIsNone(other.claim_reminder(self.key,rid))
        other.finish_reminder(rid,True)
        self.assertEqual(other.reminders(self.key),[])
        rid=other.add_reminder(self.key,"test",100)
        other.claim_reminder(self.key,rid)
        other.initialize()
        self.assertEqual(other.reminders(self.key)[0][-1],"failed")
        other.forget(self.key)
        self.assertEqual(other.reminders(self.key),[])

    def test_deleted_event_declarations_not_replayed(self):
        self.m.set_profile(self.key,True)
        self.m.save_episode(self.key,"flight sim","passed test")
        self.m.append(self.key,"remember event: flight sim = passed test","Saved")
        self.m.forget_episode(self.key,"flight sim")
        self.assertEqual(self.m.prompt_history(self.key,"flight sim",8,profile_enabled=True),([],[]))
        self.assertEqual(self.m.summary(self.key),[])

    def test_episode_and_reminder_delete_is_scoped(self):
        self.m.set_profile(self.key,True)
        self.m.save_episode(self.key,"game","Won a match")
        self.m.add_reminder(self.key,"check server",100)
        self.m.add_reminder((1,3),"other reminder",100)
        self.assertFalse(self.m.forget_episode((1,3),"game"))
        self.m.forget(self.key)
        self.assertEqual(self.m.episodes(self.key),[])
        self.assertEqual(len(self.m.reminders((1,3))),1)


class StructuredTests(unittest.IsolatedAsyncioTestCase):
    async def test_structured_pipeline_one_call(self):
        client=AsyncMock()
        client.search.return_value=[S]
        ask=AsyncMock(return_value=json.dumps({"claims":[{"text":"Headwinds lower speed over the ground","sources":[1]},
                                                          {"text":"Tailwinds boost ground speed","sources":[1]}]}))
        result=await research_response(client,None,Q,ask,4096,650)
        self.assertTrue(result.startswith("Headwinds lower"))
        self.assertIn("[1]",result)
        self.assertIn(S.url,result)
        self.assertEqual(ask.await_count,1)
        self.assertEqual(ask.call_args.kwargs["response_format"],research_schema(1))

    def test_invalid_structured_claims(self):
        for raw in ("{", '{"claims":[]}', '{"claims":[{"text":"Headwinds increase ground speed","sources":[1]}]}',
                    '{"claims":[{"text":"Headwinds reduce ground speed","sources":[true]}]}',
                    '{"claims":[{"text":"Headwinds reduce ground speed","sources":[9]}]}',
                    '{"claims":[{"text":"Headwinds reduce ground speed by 99 knots","sources":[1]}]}',
                    '{"claims":[{"text":"Read https://evil.example","sources":[1]}]}'):
            self.assertIsNone(render_structured(raw,[S],Q)[0],raw)

    async def test_cache_expiration_and_current(self):
        client=ResearchClient(ResearchSettings(mode="manual", wikipedia=False, brave_key="key"))
        client._brave=AsyncMock(return_value=[S])
        self.assertTrue(await client.search(None,Q))
        calls=client._brave.await_count
        self.assertTrue(await client.search(None,Q))
        self.assertEqual(client._brave.await_count,calls)
        with patch("research.time.monotonic",return_value=10**10):
            await client.search(None,Q)
        self.assertGreater(client._brave.await_count,calls)

    async def test_ollama_format_payload_cpu_settings(self):
        settings=InferenceSettings(context=4096,threads=4)
        ai=OllamaClient("http://test", "qwen2.5:3b",settings)
        session=Session(Response(body={"message":{"content":'{"claims":[]}'}, "done_reason":"stop"}))
        result=await ai.chat(session,[{"role":"user","content":"question"}],
                             response_format=research_schema(1))
        self.assertEqual(result,'{"claims":[]}')
        payload=session.requests[0][1]
        self.assertEqual(payload["format"],research_schema(1))
        self.assertEqual(payload["options"]["num_thread"],4)
        self.assertEqual(payload["options"]["num_ctx"],4096)
        self.assertEqual(payload["options"]["num_gpu"],0)


class DiscordIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_registered_commands_and_private_reminder_delivery(self):
        import bot
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            instance = bot.DodgyDaveBot()
            instance.memory = ConversationMemory(Path(folder) / "test.db")
            instance.memory.initialize()
            key=(11,22)
            rid=instance.memory.add_reminder(key,"finish task",1)
            user=SimpleNamespace(send=AsyncMock())
            with patch.object(instance,"get_user",return_value=user) as lookup:
                await instance.deliver_reminder(key,rid)
                await instance.deliver_reminder(key,rid)
                lookup.assert_called_once_with(22)
                user.send.assert_awaited_once()
                self.assertIn("finish task",user.send.call_args.args[0])
                self.assertEqual(instance.memory.reminders(key),[])
            names={c.name for c in bot.bot.tree.get_commands()}
            self.assertTrue({"complaint","research","calculate","memory","forget","profile","remember","memories","forget_fact","botstatus",
                             "episode","episodes","forget_episode","mode","remind","reminders","cancel_reminder","utility","health"} <= names)
