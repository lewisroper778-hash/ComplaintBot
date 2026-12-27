import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
from contextlib import asynccontextmanager
from harry_takeover import ADAM_SIGNOFFS,TOM_SIGNOFFS,SignoffRotation,tom_target,invited_flirting
from memory import ConversationMemory

class SignoffTests(unittest.IsolatedAsyncioTestCase):
    def test_rotation_scope_and_data(self):
        r=SignoffRotation()
        for who, pool in (("adam",ADAM_SIGNOFFS),("tom",TOM_SIGNOFFS)):
            texts=[r.decorate(who,"First sentence. Second sentence!") for _ in pool]
            self.assertEqual(len(set(texts)),len(pool))
            self.assertEqual(texts[0],r.decorate(who,"First sentence. Second sentence!"))
            self.assertEqual(r.decorate(who,"Example: `print(2)`"),"Example: `print(2)`")
            self.assertEqual(r.decorate(who,"See https://example.org"),"See https://example.org")
            r.set_blocked(who,True)
            self.assertEqual(r.decorate(who,"Hello"),"Hello")
        self.assertTrue(tom_target(SimpleNamespace(id=12,name="Thomaswilk",display_name="Tom")))
        self.assertFalse(tom_target(SimpleNamespace(id=13,name="imposter",display_name="thomaswilk")))
        self.assertFalse(tom_target(SimpleNamespace(id=12,name="thomaswilk"),"13"))
        self.assertTrue(invited_flirting("Dave, flirt with me"))
        self.assertFalse(invited_flirting("Dave flirt with Tom"))

    async def test_tom_own_opt_in_and_stop(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.process_commands=AsyncMock()
            b.deliver=AsyncMock()
            m=SimpleNamespace(content="Dave, hello",author=SimpleNamespace(id=22,bot=False,name="thomaswilk",display_name="Tom"),channel=SimpleNamespace(id=11,typing=typing),reference=None,webhook_id=None,attachments=[],reply=AsyncMock())
            with patch.dict("os.environ",{"DAVE_TOM_USER_ID":"","DAVE_TOM_USERNAME":"thomaswilk"}),patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"INSTANT_BANTER",True),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock(return_value="Hello, mate.")) as live:
                await b.on_message(m)
                self.assertFalse(any(b.deliver.call_args.args[2].endswith(x) for x in TOM_SIGNOFFS))
                b.memory.remember((11,22),"banter","yes")
                await b.on_message(m)
                self.assertTrue(b.deliver.call_args.args[2].endswith(TOM_SIGNOFFS[0]))
                await b.on_message(m)
                self.assertTrue(b.deliver.call_args.args[2].endswith(TOM_SIGNOFFS[1]))
                ask.assert_not_awaited()
                live.assert_not_awaited()
                m.content="Dave, stop flirting with me"
                await b.on_message(m)
                m.content="Dave, hello"
                await b.on_message(m)
                self.assertFalse(any(b.deliver.call_args.args[2].endswith(x) for x in TOM_SIGNOFFS))
                ask.assert_not_awaited()

