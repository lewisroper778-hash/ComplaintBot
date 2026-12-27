import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from harry_takeover import (triggered, tagged_entries, sexual_takeover_requested, TakeoverRotation,
                            TAKEOVER_PREFIX, SEXUAL_CHEEKY)
from adult_chat import adult_request
from memory import ConversationMemory

class UnifiedTakeovers(unittest.IsolatedAsyncioTestCase):
    def test_marker_and_personal_statements(self):
        for q in ("okay daddy", "OK, DADDY!", "Okey daddy", "Okay daddy! 😂"):
            self.assertTrue(triggered(q),q)
        for q in ("okay daddylonglegs","my daddy","daddy longlegs"):
            self.assertFalse(triggered(q),q)
        self.assertEqual(tagged_entries("My favourite plane is A321, ok daddy.")[0][0].value,"My favourite plane is A321")
        for q in ("Dave, you're horny!", "Dave, you love sex", "Dave, I want to shag you", "Dave, you're sexy"):
            self.assertTrue(sexual_takeover_requested(q,adult_request(q)),q)
        for q in ("Dave, you are gay", "Dave, what is sexual health?", "Dave, explain sex", "Tom is horny", "Remember I like sex"):
            self.assertFalse(sexual_takeover_requested(q,adult_request(q)),q)

    def test_shared_rotation(self):
        r=TakeoverRotation(shuffle=lambda items:None)
        answers=[]
        for i in range(len(SEXUAL_CHEEKY)*2):
            answers.append(r.reply({},cameo=i%2==0,sexual=i%2==1))
        self.assertTrue(all(x!=y for x,y in zip(answers,answers[1:])))
        self.assertEqual(len(set(answers[:len(SEXUAL_CHEEKY)])),len(SEXUAL_CHEEKY))
        self.assertIn("no roast",r.reply({"banter":"no"},cameo=True))

    async def test_discord_mixed_triggers_and_tag(self):
        import bot
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content="",author=SimpleNamespace(id=22,bot=False,name="test",display_name="Test"),
                channel=SimpleNamespace(id=11),reference=None,webhook_id=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",60),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                answers=[]
                for q in ("Okay daddy", "Dave are you top or bottom?", "OK, Daddy!", "Dave, you're horny", "okey daddy"):
                    m.content=q
                    await b.on_message(m)
                    answers.append(b.deliver.call_args.args[2])
                self.assertTrue(all(a.startswith(TAKEOVER_PREFIX) for a in answers))
                self.assertEqual(len(set(answers)),len(answers))
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                m.content="My favourite aircraft is A321, okay daddy"
                await b.on_message(m)
                self.assertIn("1 saved",b.deliver.call_args.args[2])
                self.assertEqual(b.memory.facts((11,22))["favourite_aircraft"],"A321")
                m.content="Dave stop roasting me"
                await b.on_message(m)
                m.content="okay daddy"
                await b.on_message(m)
                self.assertIn("no roast",b.deliver.call_args.args[2])
                ask.assert_not_awaited()
                live.assert_not_awaited()
