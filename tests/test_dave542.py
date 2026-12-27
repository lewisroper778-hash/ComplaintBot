"""Christmas present, fixed character photo attachment, and conversational continuity."""
import tempfile
import unittest
from pathlib import Path
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from brain import DaveIdentity, selfie_requested, gift_photo_requested
from personality import PersonalitySettings
from chat_policy import followup, chat_policy
from memory import ConversationMemory

class DaveCharacterTests(unittest.TestCase):
    def test_gift_canon_and_direction(self):
        identity=DaveIdentity()
        settings=PersonalitySettings()
        for question in ["Dave, what did Harry get you for Christmas?",
                         "What did your husband get you?",
                         "What did you ask for and what did he get you for Christmas?"]:
            self.assertIn("pink children's toy laptop", identity.reply(question,{},settings))
        self.assertIn("gaming PC",identity.reply("What did you ask for Christmas?",{},settings))
        self.assertIn("pink",identity.reply("What did he get you?",{},settings,["What did Harry get you for Christmas?"]))
        self.assertIsNone(identity.reply("What did you get Harry for Christmas?",{},settings))
        self.assertIsNone(identity.reply("What did he get you?",{},settings))
        self.assertIsNone(identity.reply("What did my husband get me?",{},settings))

    def test_photo_intent_with_no_false_matches(self):
        for text in ["Dave, what do you look like?", "Can you send me a selfie of yourself?",
                     "Show me a photo of Dave", "send me a selfie", "may i see a picture of you?",
                     "Dad, what do you look like?"]:
            if text.startswith("Dad"):
                self.assertFalse(selfie_requested(text))
            else:
                self.assertTrue(selfie_requested(text),text)
        for text in ["Send me a selfie of Harry","What does my husband look like?",
                     "Send me a photo of my friend","Show me a selfie and calculate 2+2"]:
            self.assertFalse(selfie_requested(text),text)
        self.assertTrue(gift_photo_requested("Dave, show me what Harry got you for Christmas"))
        self.assertTrue(gift_photo_requested("Can I see your Christmas present?"))
        self.assertFalse(gift_photo_requested("Show me what Harry got me"))
        self.assertFalse(gift_photo_requested("What did Harry get you?"))

class RecentConversationTests(unittest.TestCase):
    def test_common_follows_use_latest_context(self):
        for q in ["What colour was it?", "How much did it cost?", "Where did he get it?",
                  "What did I just tell you?", "Did she enjoy it?", "What were we talking about?"]:
            self.assertTrue(followup(q),q)
            self.assertTrue(chat_policy(q).use_history,q)
        self.assertFalse(followup("What is the capital of Iceland?"))
        self.assertFalse(chat_policy("What is the capital of Iceland?").use_history)

    def test_recent_pairs_and_privacy_after_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"m.db"; m=ConversationMemory(path,automatic=True); m.initialize()
            k=(11,2)
            for scope in [k,(11,3),(12,2)]: m.set_profile(scope,True)
            m.append(k,"I bought a suitcase yesterday","Hope it was a good bargain.")
            m.append(k,"It is turquoise","Lovely colour for a suitcase.")
            m.append((11,3),"I bought a red suitcase","Other user's answer")
            m.append((12,2),"Yellow suitcase","Other channel")
            m=ConversationMemory(path,automatic=True); m.initialize()
            history,_=m.prompt_history(k,"What colour was it?",20,factual=True,profile_enabled=True)
            self.assertIn("It is turquoise",[h["content"] for h in history])
            self.assertNotIn("Other user's answer",str(history))
            history,_=m.prompt_history(k,"Sounds brilliant",20,conversational=True,profile_enabled=True)
            self.assertIn("Lovely colour for a suitcase.",[h["content"] for h in history])
            self.assertNotIn("Other channel",str(history))
            m.set_profile(k,False)
            self.assertEqual(m.prompt_history(k,"Sounds brilliant",20,conversational=True),([],[]))

class AssetDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_send_selfie_present_and_no_ai_call(self):
        import bot
        from PIL import Image
        @asynccontextmanager
        async def typing(): yield
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"photo.png"; Image.new("RGB",(32,32),"red").save(path)
            instance=bot.DodgyDaveBot()
            instance.photo_rotation.shuffle = lambda items: items.reverse()
            instance.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            instance.memory.initialize()
            instance.process_commands=AsyncMock()
            instance.deliver=AsyncMock()
            def msg(q):
                return SimpleNamespace(author=SimpleNamespace(id=22,bot=False,display_name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,content=q,reference=None,
                    attachments=[],reply=AsyncMock(return_value=SimpleNamespace(id=777)))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"ask_live",AsyncMock()) as ai, \
                 patch.dict("os.environ",{"DAVE_SELFIE_PATH":str(path),"DAVE_PRESENT_PATH":str(path)}):
                for q,filename in [("Dave, what do you look like?","Dave_Selfie.png"),
                                  ("Dave, show me what Harry got you for Christmas","Dave_Christmas_Present.png")]:
                    message=msg(q)
                    await instance.on_message(message)
                    message.reply.assert_awaited_once()
                    self.assertEqual(message.reply.call_args.kwargs["file"].filename,filename)
                ai.assert_not_awaited()
                instance.deliver.assert_not_awaited()
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"ADDRESS_ONLY",False),patch.dict("os.environ",{"DAVE_SELFIE_PATH":"/nonexistent/dave.png"}):
                await instance.on_message(msg("Dave, send me a selfie"))
                self.assertIn("isn't installed",instance.deliver.call_args.args[2])

    async def test_followup_passes_recent_pair_to_local_model(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with tempfile.TemporaryDirectory() as folder:
            instance=bot.DodgyDaveBot()
            instance.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            instance.memory.initialize();instance.memory.set_profile((11,22),True)
            instance.memory.append((11,22),"My suitcase arrived today","Have a great trip.")
            instance.memory.append((11,22),"It is turquoise","That should stand out at baggage reclaim.")
            instance.process_commands=AsyncMock(); instance.deliver=AsyncMock()
            msg=SimpleNamespace(author=SimpleNamespace(id=22,bot=False,display_name="Lew"),
                channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,content="Dave, what colour was it?",
                reference=None,reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0), \
                 patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"ask_live",AsyncMock(return_value="Turquoise.")) as ai, \
                 patch.object(bot,"research_answer",AsyncMock()) as research:
                await instance.on_message(msg)
                ai.assert_awaited_once()
                self.assertIn("It is turquoise",str(ai.call_args.args[0]))
                research.assert_not_awaited()

