import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from pathlib import Path
from brain import meme_catchphrase, RONNIE_PICKERING_REPLY, MUFFIN_MAN_REPLY
from memory import ConversationMemory

class MemeCatchphrases(unittest.IsolatedAsyncioTestCase):
    def test_phrases(self):
        for q in ("Dave, do you know who Ronnie Pickering is?", "Do you know Ronnie Pickering?", "Who is Ronnie Pickering?", "Hey Dave, have you heard of Ronnie Pickering?", "Do you know who Ronnie Pickering is, Dave?"):
            self.assertEqual(meme_catchphrase(q), RONNIE_PICKERING_REPLY, q)
        for q in ("Do you know the muffin man?", "Dave, do you know the muffin man?", "DO YOU KNOW THE MUFFIN MAN?!", "Have you heard of the muffin man?", "Who is the muffin man, Dave?"):
            self.assertEqual(meme_catchphrase(q), MUFFIN_MAN_REPLY, q)
        for q in ("Tell me about Ronnie Pickering", "Do you know who Ronnie Pickering is and why he is famous?", "Translate do you know the muffin man", "Remember the muffin man", "I like muffins", "Who wrote the muffin man?", "Do you know a different muffin man?"):
            self.assertIsNone(meme_catchphrase(q),q)

    async def test_discord_direct_and_reply_gate(self):
        import bot
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b._connection.user=SimpleNamespace(id=999)
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content="",author=SimpleNamespace(id=22,bot=False,name="adamtheduke_",display_name="Adam"),
                channel=SimpleNamespace(id=11),reference=None,webhook_id=None,attachments=[],reply=AsyncMock(return_value=SimpleNamespace(id=777)))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",60),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                for q,expected in (("Do you know who Ronnie Pickering is?",RONNIE_PICKERING_REPLY),("Dave, do you know the muffin man?",MUFFIN_MAN_REPLY),("DO YOU KNOW THE MUFFIN MAN?",MUFFIN_MAN_REPLY)):
                    m.content=q
                    await b.on_message(m)
                    self.assertEqual(m.reply.call_args.args[0],expected)
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                m.reference=SimpleNamespace(message_id=456)
                b.resolve_reply=AsyncMock(return_value=SimpleNamespace(id=456,author=SimpleNamespace(id=23)))
                before=m.reply.call_count
                await b.on_message(m)
                self.assertEqual(m.reply.call_count,before)
                ask.assert_not_awaited()
                live.assert_not_awaited()
