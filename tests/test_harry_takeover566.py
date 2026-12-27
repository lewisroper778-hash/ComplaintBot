import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from adult_chat import adult_request
from harry_takeover import sexual_takeover_requested, TakeoverRotation, TAKEOVER_PREFIX, SEXUAL_CHEEKY
from instant_banter import top_bottom_reply
from personality import PersonalitySettings
from memory import ConversationMemory

def trigger(q):
    return sexual_takeover_requested(q, adult_request(q), bool(top_bottom_reply(q, {}, PersonalitySettings())))

class HarryTakeover566(unittest.IsolatedAsyncioTestCase):
    def test_natural_language_and_exclusions(self):
        for q in ("Dave, are you top or bottom?", "Dave, do you and Harry have sex?",
                  "Dave would you shag me?", "Dave what is your body count?",
                  "Dave, send me a dick pic", "Dave, are you horny?", "Dave, do you have any kinks?"):
            self.assertTrue(trigger(q), q)
        for q in ("Dave what's your favourite plane?", "Can you explain oral sex?", "What is sexual consent?",
                  "What is your sexuality?", "Are you top or bottom of the leaderboard?",
                  "Show me a photo of you and Harry", "What colour is your bedroom?",
                  "Who would you kiss who would you marry and who would you kill?",
                  "Remember I'm a bottom"):
            self.assertFalse(trigger(q), q)

    def test_rotation(self):
        r=TakeoverRotation(shuffle=lambda x:None)
        answers=[r.reply({},sexual=True) for _ in range(len(SEXUAL_CHEEKY)*2)]
        self.assertEqual(len(set(answers[:len(SEXUAL_CHEEKY)])),len(SEXUAL_CHEEKY))
        self.assertTrue(all(a!=b for a,b in zip(answers,answers[1:])))
        self.assertTrue(all(a.startswith(TAKEOVER_PREFIX) and "Scripted Harry cameo" in a for a in answers))
        self.assertNotIn("fuck",r.reply({"banter":"no"},sexual=True))

    async def test_discord_private_route(self):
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
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",60),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                answers=[]
                for q in ("Dave, are you top or bottom?","Dave would you shag me?","Dave do you and Harry have sex?","Dave, send me a dick pic"):
                    m.content=q
                    await b.on_message(m)
                    answers.append(b.deliver.call_args.args[2])
                self.assertEqual(len(set(answers)),4)
                self.assertTrue(all(a.startswith(TAKEOVER_PREFIX) for a in answers))
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                ask.assert_not_awaited()
                live.assert_not_awaited()
