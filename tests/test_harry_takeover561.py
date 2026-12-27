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
