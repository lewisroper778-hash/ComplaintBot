import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from harry_takeover import (harry_roast_requested, TakeoverRotation, TAKEOVER_PREFIX,
                            SEXUAL_CHEEKY, ROAST_CHEEKY, ROAST_CLEAN)
from memory import ConversationMemory

class HarryRoasts(unittest.IsolatedAsyncioTestCase):
    def test_only_direct_self_invitation(self):
        for q in ("Harry, roast me", "Harry rip into me", "Dave, get Harry to roast me",
                  "Dave, can you ask Harry to take the piss out of me?", "Harry, roast me, don't hold back!"):
            self.assertTrue(harry_roast_requested(q), q)
        for q in ("Harry roast Tom", "Dave get Harry to roast Leo", "Tell me what Harry said", "Remember Harry roast me", "Harry stop roasting me", "Harry roast me and Adam"):
            self.assertFalse(harry_roast_requested(q), q)

    def test_banks_and_boundaries(self):
        r=TakeoverRotation(shuffle=lambda a:None)
        automatic=[r.reply({},sexual=True) for _ in range(len(SEXUAL_CHEEKY))]
        stronger=[r.reply({"banter":"yes"},sexual=True) for _ in range(len(ROAST_CHEEKY))]
        self.assertEqual(len(set(automatic)),len(SEXUAL_CHEEKY))
        self.assertEqual(len(set(stronger)),len(ROAST_CHEEKY))
        self.assertTrue(all(not any(line in answer for line in ROAST_CHEEKY) for answer in automatic))
        self.assertTrue(all(any(line in answer for line in ROAST_CHEEKY) for answer in stronger))
        for profile in ({"banter":"no"},{"banter":"mild"},{"mode":"supportive"},{"mode":"technical"}):
            self.assertIn("no roast",r.reply(profile,roast=True))
        clean_answer = r.reply({},roast=True,serious=True)
        self.assertTrue(any(line in clean_answer for line in ROAST_CLEAN))

    async def test_chat_roast_no_inference_and_stop(self):
        import bot
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.process_commands=AsyncMock()
            b.deliver=AsyncMock()
            m=SimpleNamespace(content="",author=SimpleNamespace(id=22,bot=False,name="test",display_name="Test"),
                channel=SimpleNamespace(id=11),reference=None,webhook_id=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                for q in ("Harry roast me", "Dave get Harry to roast me", "Harry rip into me"):
                    m.content=q
                    await b.on_message(m)
                    answer=b.deliver.call_args.args[2]
                    self.assertTrue(answer.startswith(TAKEOVER_PREFIX))
                    self.assertTrue(any(line in answer for line in ROAST_CHEEKY))
                self.assertEqual(b.memory.count((11,22)),0)
                m.content="Dave stop roasting me"
                await b.on_message(m)
                m.content="Harry roast me"
                await b.on_message(m)
                self.assertIn("no roast",b.deliver.call_args.args[2])
                m.author=SimpleNamespace(id=23,bot=False,name="other",display_name="Other")
                await b.on_message(m)
                self.assertTrue(any(line in b.deliver.call_args.args[2] for line in ROAST_CHEEKY))
                ask.assert_not_awaited()
                live.assert_not_awaited()
