import unittest
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
from memory import ConversationMemory

class ReplyTargetTests(unittest.IsolatedAsyncioTestCase):
    async def test_other_members_replies_not_dave(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b._connection.user=SimpleNamespace(id=999)
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            parent=SimpleNamespace(id=456,author=SimpleNamespace(id=23),channel=SimpleNamespace(id=11),content="A private conversational turn")
            b.resolve_reply=AsyncMock(return_value=parent)
            m=SimpleNamespace(content="What do you think?",author=SimpleNamespace(id=22,bot=False,display_name="Adam",name="adamtheduke_"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=SimpleNamespace(message_id=456),attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live,patch.object(bot,"media_enabled",return_value=True):
                for mode in (True,False):
                    with patch.object(bot,"ADDRESS_ONLY",mode):
                        for text in ("What do you think?", "SGVsbG8=", "Okay daddy", "remember my favourite colour is red"):
                            m.content=text
                            await b.on_message(m)
                        m.attachments=[SimpleNamespace(filename="picture.jpg")]
                        await b.on_message(m)
                        m.attachments=[]
                # No memory, output or cooldown changes from ignored replies.
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                self.assertEqual(b.cooldowns,{})
                b.deliver.assert_not_awaited()
                m.reply.assert_not_awaited()
                ask.assert_not_awaited()
                live.assert_not_awaited()
                # Explicitly invite Dave while replying to another user.
                with patch.object(bot,"ADDRESS_ONLY",True):
                    m.content="Dave, decode binary: 01001000 01101001"
                    await b.on_message(m)
                    self.assertIn("Hi",b.deliver.call_args.args[2])
                    m.content="<@999> decode binary: 01001000 01101001"
                    await b.on_message(m)
                    self.assertIn("Hi",b.deliver.call_args.args[2])
                    # A real reply to Dave works without a mention.
                    parent.author.id=999
                    m.content="SGVsbG8="
                    await b.on_message(m)
                    self.assertIn("Hello",b.deliver.call_args.args[2])
                    # Deleted/unavailable reply target does not get guessed.
                    b.resolve_reply.return_value=None
                    before=b.deliver.call_count
                    m.content="SGVsbG8="
                    await b.on_message(m)
                    self.assertEqual(b.deliver.call_count,before)
                    # A tracked reply to Dave remains valid.
                    b.reply_owners[456]=(11,22)
                    await b.on_message(m)
                    self.assertEqual(b.deliver.call_count,before+1)
                    self.assertIn("Hello",b.deliver.call_args.args[2])
