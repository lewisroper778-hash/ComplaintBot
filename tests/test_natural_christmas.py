import unittest
import asyncio
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from memory import ConversationMemory
from christmas import christmas_day, CHRISTMAS_MESSAGE
from natural_media import PendingMedia, run_natural, nonpersonal_assertion, speech_assertion, natural_candidate

class ChristmasTests(unittest.TestCase):
    def test_uk_time_and_once(self):
        for h,m,expected in ((8,59,None),(9,0,"2026-12-25"),(9,59,"2026-12-25"),(10,0,None)):
            self.assertEqual(christmas_day(datetime(2026,12,25,h,m,tzinfo=timezone.utc)),expected)
        self.assertIsNone(christmas_day(datetime(2026,12,24,9,0,tzinfo=timezone.utc)))
        for name in ("@everyone","Dodgy Dave","Harry","these little fucking munters","Chardonnay","Kevin McNugget","Barry Biscuit"):
            self.assertIn(name,CHRISTMAS_MESSAGE)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"m.db";m=ConversationMemory(path,automatic=True);m.initialize()
            self.assertTrue(m.claim_christmas(123,"2026-12-25"))
            m=ConversationMemory(path,automatic=True);m.initialize()
            self.assertFalse(m.claim_christmas(123,"2026-12-25"))
            self.assertTrue(m.claim_christmas(123,"2027-12-25"))
    def test_silent_terms_preserve_optout(self):
        with tempfile.TemporaryDirectory() as folder:
            m=ConversationMemory(Path(folder)/"m.db",automatic=True);m.initialize()
            self.assertTrue(m.enroll_under_terms((1,2)))
            m.set_profile((1,2),False)
            self.assertFalse(m.enroll_under_terms((1,2)))
            self.assertFalse(m.profile_enabled((1,2)))

class NaturalMediaTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        async def image(interaction,a,q,attested):
            self.image_call=(a,q,attested)
            await interaction.followup.send("Image result",ephemeral=True)
        async def doc(interaction,a,q):
            self.doc_call=(a,q)
            await interaction.followup.send("Local document result",ephemeral=True)
        async def transcript(interaction,t):
            self.transcript=t
            await interaction.followup.send("Transcript result",ephemeral=True)
        async def web(interaction,url,q):
            self.url=url
            await interaction.followup.send("Web result",ephemeral=True)
        self.bot=SimpleNamespace(pending_media=PendingMedia(),cloud=SimpleNamespace(enabled=True),
            media_handlers={"describe_image":image,"read_document":doc,"analyse_transcript":transcript,"summarise_page":web})
    def message(self,filename=None,user=2):
        return SimpleNamespace(guild=SimpleNamespace(),author=SimpleNamespace(id=user),channel=SimpleNamespace(id=11),
            attachments=[SimpleNamespace(filename=filename)] if filename else [])
    async def test_normal_image_direct_local_and_inline_cloud_assertion(self):
        with patch.dict("os.environ",{"DAVE_VISION_MODEL":""}):
            msg=self.message("photo.png")
            result=await run_natural(self.bot,msg,"Dave, what's in this?",(11,2))
            self.assertEqual(result,("Image result",False))
            self.assertEqual(self.image_call,(msg.attachments[0],"what's in this?",False))
            self.assertFalse(self.bot.pending_media.items)
            result=await run_natural(self.bot,msg,"",(11,2))
            self.assertEqual(result,("Image result",False))
            self.assertFalse(self.image_call[2])
            result=await run_natural(self.bot,msg,"Dave, read this privately",(11,2))
            self.assertEqual(result,("Image result",True))
            self.assertFalse(self.image_call[2])
            result=await run_natural(self.bot,msg,"Dave, it's nonpersonal; read the text",(11,2))
            self.assertEqual(result,("Image result",False))
            self.assertTrue(self.image_call[2])
            self.assertEqual(self.image_call[1],"Read the text.")
            self.assertIsNone(await run_natural(self.bot,self.message(user=3),"Dave, it's nonpersonal",(11,3)))
            result=await run_natural(self.bot,self.message("report.pdf"),"Dave, read this privately",(11,2))
            self.assertEqual(result,("Local document result",True))

    async def test_video_still_requires_cloud_eligibility(self):
        with patch.dict("os.environ",{"DAVE_VISION_MODEL":""}):
            result=await run_natural(self.bot,self.message("clip.mp4"),"Dave, what's in this?",(11,2))
            self.assertIn("nonpersonal", result[0])
            self.assertTrue(self.bot.pending_media.items)
            self.assertIsNone(await run_natural(self.bot,self.message(user=3),"Dave, it's nonpersonal",(11,3)))
    async def test_transcript_web_social_route(self):
        self.assertEqual(await run_natural(self.bot,self.message(),"Dave, summarise this transcript: My supplied captions",(11,2)),("Transcript result",False))
        self.assertEqual(self.transcript,"My supplied captions")
        result=await run_natural(self.bot,self.message(),"Dave, summarise this article https://example.org/story",(11,2))
        self.assertEqual(result,("Web result",False))
        self.assertEqual(self.url,"https://example.org/story")
        self.assertIsNone(await run_natural(self.bot,self.message(),"Dave, thoughts on https://www.instagram.com/reel/abc/",(11,2)))
    def test_confirmation_expiry_and_negative(self):
        self.assertTrue(nonpersonal_assertion("Dave, it's nonpersonal"))
        self.assertFalse(nonpersonal_assertion("Dave, it's not nonpersonal"))
        self.assertTrue(speech_assertion("Dave, this is authorised speech"))
        self.assertFalse(speech_assertion("This is not authorised speech"))
        clock=[10]
        pending=PendingMedia(lambda:clock[0]);pending.set((1,2),"image",object(),"question",False)
        clock[0]=311
        self.assertIsNone(pending.confirmed((1,2),"it's nonpersonal"))

class DiscordChristmasTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_mention_options_and_duplicate_prevention(self):
        import bot
        with tempfile.TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot();b.memory=ConversationMemory(Path(folder)/"m.db");b.memory.initialize()
            channel=SimpleNamespace(id=11,guild=SimpleNamespace(id=44),send=AsyncMock())
            with patch.object(b,"get_channel",return_value=channel),patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"GUILD_ID",44),patch.dict("os.environ",{"DAVE_CHRISTMAS_CHANNEL_ID":"","DAVE_CHRISTMAS_VIDEO_PATH":str(Path(folder)/"not-created.mp4")}):
                self.assertTrue(await b.send_christmas("2026-12-25"))
                self.assertFalse(await b.send_christmas("2026-12-25"))
                channel.send.assert_awaited_once()
                self.assertIn("@everyone",channel.send.call_args.args[0])
                mentions=channel.send.call_args.kwargs["allowed_mentions"]
                self.assertTrue(mentions.everyone)
                self.assertFalse(mentions.roles)
                self.assertFalse(mentions.users)
