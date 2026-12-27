import unittest
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from harry_takeover import triggered, tagged_entries, takeover_reply
from memory import ConversationMemory

class HarryTakeoverTests(unittest.IsolatedAsyncioTestCase):
    def test_markers_and_privacy(self):
        self.assertTrue(triggered("OKAY, DADDY!"))
        self.assertTrue(triggered("Okay daddy, I like planes"))
        self.assertFalse(triggered("okay daddylonglegs"))
        entries, skipped = tagged_entries("I like Airbus, Okay, daddy. My favourite colour is blue, okay daddy! Other text.")
        self.assertEqual([e.value for e in entries], ["I like Airbus","My favourite colour is blue"])
        self.assertEqual(skipped,0)
        self.assertEqual(tagged_entries("Okay daddy, this is just a joke")[0],())
        self.assertEqual(tagged_entries("Okay daddy!")[0],())
        self.assertEqual(tagged_entries("My password is xyz, okay daddy. Stop remembering me, okay daddy.")[1],2)
        self.assertIn("fictional phone takeover",takeover_reply({}))
        self.assertIn("fuck",takeover_reply({}))
        self.assertNotIn("fuck",takeover_reply({"banter":"no"}))

    async def test_discord_memory_tag_and_cameo(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.memory.set_profile((11,23),False)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            b.cloud.enabled=False
            def msg(q,uid=22):
                return SimpleNamespace(content=q,author=SimpleNamespace(id=uid,bot=False,display_name="Lew",name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(msg("My favourite aircraft is A321, okay daddy."))
                self.assertIn("Harry",b.deliver.call_args.args[2])
                self.assertIn("1 saved",b.deliver.call_args.args[2])
                self.assertEqual(b.memory.episodes((11,22))[0][1],"My favourite aircraft is A321")
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.facts((11,22))["favourite_aircraft"],"A321")
                await b.on_message(msg("My favourite aircraft is A321, okay daddy."))
                self.assertIn("1 already saved",b.deliver.call_args.args[2])
                await b.on_message(msg("Okay daddy, what a surprise"))
                self.assertEqual(len(b.memory.episodes((11,22))),1)
                await b.on_message(msg("I like Airbus, okay daddy",23))
                self.assertEqual(b.memory.episodes((11,23)),[])
                await b.on_message(msg("Dave, stop remembering me, okay daddy"))
                self.assertTrue(b.memory.opted_out((11,22)))
                ask.assert_not_awaited()
                live.assert_not_awaited()

    def test_adam_signoff_and_exact_math(self):
        from harry_takeover import adam_target, adam_signoff
        from calculator import chat_calculation
        adam=SimpleNamespace(id=1,name="AdamTheDuke_",display_name="Adam")
        fake=SimpleNamespace(id=2,name="other",display_name="AdamTheDuke_")
        self.assertTrue(adam_target(adam))
        self.assertFalse(adam_target(fake))
        self.assertFalse(adam_target(adam,"2"))
        question="A bat and ball cost £1.10. The bat costs £1 more than the ball. **How much is the ball**"
        answer=chat_calculation(question)
        self.assertIn("5p",answer)
        self.assertIn("£1.05",answer)
        self.assertEqual(adam_signoff(answer).count("Okay, Daddy."),1)
        self.assertEqual(adam_signoff(answer),answer+"\n\nOkay, Daddy.")
        self.assertEqual(adam_signoff("Yes, Okay, Daddy."),"Yes, Okay, Daddy.")
        self.assertEqual(adam_signoff("```python\nprint(1.10)\n```"),"```python\nprint(1.10)\n```")
        self.assertIn("15p",chat_calculation(question.replace("£1.10","£1.30")))

    async def test_adam_discord_math_and_optout(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.memory.set_profile((11,23),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            b.cloud.enabled=False
            def msg(text,user=22,name="AdamTheDuke_"):
                return SimpleNamespace(content=text,author=SimpleNamespace(id=user,bot=False,display_name="AdamTheDuke_",name=name),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            q="A bat and ball cost £1.10. The bat costs £1 more than the ball. **How much is the ball**"
            with patch.dict("os.environ",{"DAVE_ADAM_USER_ID":"","DAVE_ADAM_USERNAME":"adamtheduke_"}),patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(msg(q))
                result=b.deliver.call_args.args[2]
                self.assertIn("5p",result)
                self.assertEqual(result.count("Okay, Daddy."),1)
                await b.on_message(msg(q,23,"other"))
                self.assertNotIn("Daddy",b.deliver.call_args.args[2])
                await b.on_message(msg("Dave, stop calling me daddy"))
                await b.on_message(msg(q))
                self.assertNotIn("Daddy",b.deliver.call_args.args[2])
                self.assertEqual(b.memory.episodes((11,22)),[])
                ask.assert_not_awaited()
                live.assert_not_awaited()
