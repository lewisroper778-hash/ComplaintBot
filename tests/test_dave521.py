import tempfile
import unittest
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager

from memory import ConversationMemory
from conversation_upgrade import (retry_request, style_request, review_request, day_bounds,
    friendship_retraction, explicit_research, repeated_stock_phrases, generation_room)

class Upgrade521(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.addCleanup(self.dir.cleanup)
        self.m=ConversationMemory(Path(self.dir.name)/"m.db",automatic=True)
        self.m.initialize();self.k=(11,22);self.m.set_profile(self.k,True)

    def test_retry_scope_and_age(self):
        self.m.append(self.k,"What is an Airbus A321?","A questionable answer.")
        self.assertEqual(self.m.retry_target(self.k),("What is an Airbus A321?","A questionable answer."))
        self.assertIsNone(self.m.retry_target((11,23)))
        self.assertIsNone(self.m.retry_target((12,22)))
        self.m.rate_last(self.k,"negative")
        self.assertEqual(self.m.relevant(self.k,"Explain Airbus A321",2),[])
        self.assertEqual(self.m.learning_examples(self.k,"What is an Airbus A321?")[0]["answer_unverified"],"")
        with sqlite3.connect(self.m.path) as c:
            c.execute("UPDATE conversation_turns SET created_at='2000-01-01 00:00:00'")
        self.assertIsNone(self.m.retry_target(self.k))
        self.m.append(self.k,"My favourite aircraft is A321","Got it.")
        self.assertIsNone(self.m.retry_target(self.k))
        self.assertTrue(retry_request("Dave, try again"))
        self.assertFalse(retry_request("What does try again mean?"))

    def test_day_recall_and_scope(self):
        self.m.append(self.k,"I visited a museum","Cool")
        other=(11,23);self.m.set_profile(other,True);self.m.append(other,"I ate pasta","Good")
        with sqlite3.connect(self.m.path) as c:
            c.execute("UPDATE conversation_turns SET created_at='2026-07-19 23:30:00'")
        start,end=day_bounds("yesterday",datetime(2026,7,21,12,tzinfo=timezone.utc))
        self.assertEqual(start,"2026-07-19 23:00:00")
        self.assertEqual(end,"2026-07-20 23:00:00")
        self.assertEqual(self.m.day_recall(self.k,start,end),["I visited a museum"])
        self.m.set_profile(self.k,False)
        self.assertEqual(self.m.day_recall(self.k,start,end),[])
        self.assertEqual(review_request("Dave, what did we talk about yesterday?"),("day","yesterday"))
        self.assertEqual(review_request("show me my memories"),("all",""))
        self.assertIsNone(review_request("show me Tom's memories"))

    def test_style_and_research(self):
        self.assertEqual(style_request("Dave, keep your replies short"),("mode","concise"))
        self.assertEqual(style_request("You can roast me again"),("banter","yes"))
        self.assertIsNone(style_request("Roast Tom from now on"))
        self.assertEqual(friendship_retraction("Leo is no longer my friend"),"friend leo")
        self.assertEqual(explicit_research("Dave, look up the Airbus A321"),(True,"the Airbus A321"))
        self.assertEqual(explicit_research("Research my friend's private details"),(True,None))
        self.assertEqual(explicit_research("look up that"),(True,None))
        self.assertEqual(explicit_research("Hello there"),(False,None))

    def test_generation_and_repetition(self):
        self.assertEqual(repeated_stock_phrases(["Bloody hell!","A reply, bloody hell.","Other"]),("bloody hell",))
        self.assertEqual(repeated_stock_phrases(["proper noun","proper noun"]),())
        self.assertEqual(generation_room("x"*900,"y"*900,600,300),0)
        self.assertEqual(generation_room("x"*100,"y"*100,4096,400),400)

class Bot521(unittest.IsolatedAsyncioTestCase):
    async def test_retry_review_and_style(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with tempfile.TemporaryDirectory() as d:
            b=bot.DodgyDaveBot();b.memory=ConversationMemory(Path(d)/"memory.db",automatic=True);b.memory.initialize()
            b.deliver=AsyncMock();b.process_commands=AsyncMock()
            def msg(text,uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,name="lew",display_name="Lew",send=AsyncMock()),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,content=text,reply=AsyncMock())
            b.memory.set_profile((11,22),True)
            b.memory.remember((11,22),"name","Lew")
            b.memory.append((11,22),"What is atmospheric pressure?","Wrong old answer.")
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ask_live",AsyncMock(return_value="A newly considered explanation.")) as ai,patch.object(bot,"RESEARCH_SETTINGS",bot.ResearchSettings(mode="off")):
                await b.on_message(msg("Dave, try again"))
                self.assertIn("What is atmospheric pressure?",str(ai.call_args.args[0]))
                self.assertIn("independently",str(ai.call_args.args[0]))
                self.assertIn("newly considered",b.deliver.call_args.args[2])
                await b.on_message(msg("Dave, try again",23))
                self.assertIn("paste the question",b.deliver.call_args.args[2])
                review=msg("Dave, show me my memories")
                await b.on_message(review)
                review.author.send.assert_awaited()
                self.assertIn("Lew",review.author.send.call_args.args[0])
                self.assertNotIn("Lew",b.deliver.call_args.args[2])
                await b.on_message(msg("Dave, keep your replies short"))
                self.assertEqual(b.memory.facts((11,22))["mode"],"concise")


    async def test_private_review_failure_and_manual_research(self):
        import bot
        import discord
        @asynccontextmanager
        async def typing(): yield
        with tempfile.TemporaryDirectory() as d:
            b=bot.DodgyDaveBot();b.memory=ConversationMemory(Path(d)/"m.db",automatic=True);b.memory.initialize()
            b.deliver=AsyncMock();b.process_commands=AsyncMock()
            def msg(text):
                return SimpleNamespace(author=SimpleNamespace(id=22,bot=False,name="lew",display_name="Lew",send=AsyncMock()),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,content=text,reply=AsyncMock())
            b.memory.set_profile((11,22),True);b.memory.remember((11,22),"name","Lew")
            review=msg("show me my memories")
            review.author.send.side_effect=discord.HTTPException(SimpleNamespace(status=403,reason="Forbidden"),"DM blocked")
            source="A sourced explanation. [1]\n\nSources:\n[1] Example: <https://example.com/aircraft>"
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"RESEARCH_SETTINGS",bot.ResearchSettings(mode="manual")),patch.object(bot,"research_answer",AsyncMock(return_value=source)) as research:
                await b.on_message(review)
                self.assertIn("couldn't send",b.deliver.call_args.args[2])
                self.assertNotIn("Lew",b.deliver.call_args.args[2])
                await b.on_message(msg("Dave, look up the Airbus A321"))
                research.assert_awaited_once_with("the Airbus A321")
                self.assertIn("https://example.com/aircraft",b.deliver.call_args.args[2])
                await b.on_message(msg("Dave, look up my friend's personal details"))
                research.assert_awaited_once()
                self.assertIn("public topic",b.deliver.call_args.args[2])
