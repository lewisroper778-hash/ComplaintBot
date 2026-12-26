import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from morning import greeting_choice, greeting, morning_date
from natural_learning import memory_control, learning_feedback, compact_context, friendship_statement
from memory import ConversationMemory

class Memory520(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"memory.db"
        self.m=ConversationMemory(self.path,automatic=True)
        self.m.initialize()
        self.key=(11,22)
        self.m.set_profile(self.key,True)

    def test_greetings(self):
        self.assertTrue(greeting_choice("Dave, send me a good morning message every morning"))
        self.assertFalse(greeting_choice("Dave stop morning greetings"))
        self.assertIsNone(greeting_choice("What are morning greetings?"))
        self.assertIsNone(greeting_choice("stop sending Tom morning greetings"))
        self.assertFalse(self.m.set_morning((11,23),True))
        self.assertEqual(self.m.morning_candidates("2026-12-20"),[])
        self.assertTrue(self.m.set_morning(self.key,True))
        self.assertEqual(self.m.morning_candidates("2026-12-20"),[("11","22")])
        self.assertTrue(self.m.claim_morning(self.key,"2026-12-20"))
        m=ConversationMemory(self.path,automatic=True);m.initialize()
        self.assertFalse(m.claim_morning(self.key,"2026-12-20"))
        self.assertEqual(m.morning_candidates("2026-12-20"),[])
        m.set_profile((12,22),True);m.set_morning((12,22),True)
        self.assertFalse(m.claim_morning((12,22),"2026-12-20"))
        self.assertTrue(m.claim_morning((12,22),"2026-12-21"))
        m.set_morning((999,22),False)
        self.assertFalse(m.claim_morning((12,22),"2026-12-22"))
        m.set_morning(self.key,True);m.set_profile(self.key,False)
        self.assertEqual(m.morning_candidates("2026-12-22"),[])

    def test_dst_and_variation(self):
        self.assertIsNone(morning_date(datetime(2026,12,20,8,59,tzinfo=timezone.utc)))
        self.assertEqual(morning_date(datetime(2026,12,20,9,tzinfo=timezone.utc)),"2026-12-20")
        self.assertEqual(morning_date(datetime(2026,7,20,8,tzinfo=timezone.utc)),"2026-07-20")
        self.assertIsNone(morning_date(datetime(2026,7,20,11,tzinfo=timezone.utc)))
        p={"name":"Lew","favourite_aircraft":"Airbus A321","current_project":"secret private detail"}
        a=greeting(22,"2026-12-20",p);b=greeting(22,"2026-12-21",p)
        self.assertNotEqual(a,b);self.assertIn("Lew",a);self.assertIn("clear skies",a)
        self.assertNotIn("secret",a)
        self.assertNotIn("@everyone",greeting(1,"2026-12-20",{"name":"@everyone"}))

    def test_feedback_and_forgetting(self):
        self.m.append(self.key,"Explain aircraft wings","Wings create lift.")
        self.assertTrue(self.m.rate_last(self.key,"positive"))
        self.assertEqual(self.m.learning_examples(self.key,"Explain aircraft wings")[0]["feedback"],"positive")
        self.assertEqual(self.m.learning_examples((11,23),"Explain aircraft wings"),[])
        self.assertTrue(self.m.rate_last(self.key,"negative"))
        self.assertEqual(self.m.learning_examples(self.key,"Explain aircraft wings")[0]["feedback"],"negative")
        self.assertTrue(self.m.forget_last(self.key))
        self.assertEqual(self.m.learning_examples(self.key,"Explain aircraft wings"),[])
        self.assertEqual(self.m.count(self.key),0)
        self.m.remember(self.key,"favourite_aircraft","A321")
        self.m.append(self.key,"My favourite aircraft is A321","Saved.")
        self.m.forget_last(self.key)
        self.assertEqual(self.m.facts(self.key),{})
        self.assertEqual(memory_control("Dave, forget that"),("last",""))
        self.assertEqual(memory_control("forget everything about me"),("confirm",""))
        self.assertEqual(learning_feedback("that was correct"),"positive")

    def test_research_receipts(self):
        answer="A definition based on a source. [1]\n\nSources:\n[1] Example: <https://example.com/definition>"
        self.assertTrue(self.m.cache_research(self.key,"What is a turbofan?",answer,1000))
        self.assertEqual(self.m.cached_research(self.key,"What is a turbofan?",1001),answer)
        self.assertIsNone(self.m.cached_research((11,23),"What is a turbofan?",1001))
        self.assertIsNone(self.m.cached_research(self.key,"What is a turbofan?",5000))
        self.assertFalse(self.m.cache_research(self.key,"What is today's weather?",answer,1000))
        self.assertFalse(self.m.cache_research(self.key,"What is a turbofan?","Unverified",1000))
        self.m.set_profile(self.key,False);self.m.set_profile(self.key,True)
        self.assertIsNone(self.m.cached_research(self.key,"What is a turbofan?",1001))

    def test_safe_long_excerpt(self):
        self.m.append(self.key,"Explain this","Lift and drag. "*400)
        result=self.m.recent(self.key,2)
        self.assertIn("[excerpt]",result[-1]["content"])
        self.m.append(self.key,"Explain another thing","Lift and drag. "*100+" my password is hunter")
        self.assertEqual(self.m.count(self.key),1)

    def test_friendship_and_typos(self):
        from chat_policy import chat_policy
        self.assertEqual(friendship_statement("Dave, Leo is my friend"),("friend leo","You described Leo as your friend."))
        self.assertIsNone(friendship_statement("Leo is Tom's friend"))
        self.assertIsNone(friendship_statement("Imagine if Leo is my friend"))
        self.assertEqual(chat_policy("waht is a turbofan?").intent,"factual")

    def test_compaction(self):
        import json
        data={"recent_topics":["x"*2000],"profile":{"interests":"x"*1000},"previous_answer_to_revise_unverified":"important answer"}
        compact_context(data,lambda:json.dumps(data),"system","Question",512,100)
        self.assertEqual(data["previous_answer_to_revise_unverified"],"important answer")
        self.assertEqual(data["recent_topics"],[])

class Discord520(unittest.IsolatedAsyncioTestCase):
    async def test_private_delivery_once(self):
        import bot
        with tempfile.TemporaryDirectory() as d:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(d)/"m.db",automatic=True);b.memory.initialize()
            k=(11,22);b.memory.set_profile(k,True);b.memory.set_morning(k,True)
            recipient=SimpleNamespace(send=AsyncMock())
            with patch.object(b,"get_user",return_value=recipient):
                await b.deliver_morning(k,"2026-12-20")
                await b.deliver_morning(k,"2026-12-20")
                recipient.send.assert_awaited_once()
                self.assertIn("stop morning greetings",recipient.send.call_args.args[0])


