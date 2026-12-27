"""Visual context must be bounded, user-scoped and explicitly unverified."""
import unittest
from unittest.mock import patch, AsyncMock
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from natural_media import RecentVisualContext, MediaReply, visual_followup
from memory import ConversationMemory

PRIMARY = "qwen3.5:2b"
DEEP = "nemotron-3.5-bolt:e2b"
QUESTION = "Dave, double-check your aircraft identification. Are you absolutely certain about the aircraft variant, registration, airport and engine type? Separate confirmed observations from assumptions."
DESCRIPTION = "An Airbus with Lufthansa lettering; claimed A320 and registration D-AISZ."

class VisualContextTests(unittest.TestCase):
    def test_scope_expiry_privacy_and_bounds(self):
        clock = [0]
        ctx = RecentVisualContext(clock=lambda:clock[0])
        key = (11,22)
        self.assertTrue(ctx.set(key, "Describe this image", DESCRIPTION))
        self.assertEqual(ctx.get(key), ("Describe this image", DESCRIPTION))
        self.assertIsNone(ctx.get((11,23)))
        self.assertIsNone(ctx.get((12,22)))
        self.assertTrue(visual_followup(QUESTION,ctx.get(key)))
        self.assertFalse(visual_followup("What is the weather today?",ctx.get(key)))
        clock[0] = 301
        self.assertIsNone(ctx.get(key))
        self.assertFalse(ctx.set(key, "Read this screenshot", "password: hunter"))
        self.assertIsNone(ctx.get(key))
        for i in range(65):
            ctx.set((11,i), "Describe it", "A red car")
        self.assertEqual(len(ctx.items),64)
        ctx.clear((11,64))
        self.assertIsNone(ctx.get((11,64)))

    def test_followup_without_context_requests_resend(self):
        self.assertTrue(visual_followup(QUESTION))
        self.assertFalse(visual_followup("What aircraft does Lufthansa operate?"))

class DiscordVisionTests(unittest.IsolatedAsyncioTestCase):
    async def test_visual_followup_after_diagnostic_does_not_use_unrelated_memory(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            b = bot.DodgyDaveBot()
            b.memory = ConversationMemory(Path(folder)/"memory.db", automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22), True)
            b.memory.append((11,22),"An unrelated divorce discussion","Old irrelevant answer")
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            b.cloud.enabled=False
            def msg(text, user=22, attachments=None):
                return SimpleNamespace(content=text, author=SimpleNamespace(id=user,bot=False,display_name="Lew",name="Lew"),
                    channel=SimpleNamespace(id=11,typing=typing), webhook_id=None, reference=None,
                    attachments=attachments or [], reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11), patch.object(bot,"COOLDOWN_SECONDS",0), \
                    patch.object(bot,"ADDRESS_ONLY",False), patch.object(bot,"OLLAMA_MODEL",PRIMARY), patch.object(bot,"DEEP_MODEL",DEEP), \
                    patch.object(bot,"run_natural",AsyncMock(return_value=(MediaReply(DESCRIPTION,PRIMARY),False))), \
                    patch.object(bot,"ask_ollama",AsyncMock(return_value="Registration and airport are not independently verified.")) as ask, \
                    patch.object(bot,"ask_live",AsyncMock()) as other:
                await b.on_message(msg("Dave, describe this image",attachments=[SimpleNamespace(filename="plane.jpg")]))
                self.assertIn(DESCRIPTION,str(b.recent_visual.get((11,22))))
                self.assertNotIn(DESCRIPTION,str(b.memory.recent((11,22),6)))
                await b.on_message(msg("Dave, which model answered that?"))
                self.assertIn(PRIMARY,b.deliver.call_args.args[2])
                await b.on_message(msg(QUESTION))
                ask.assert_awaited_once()
                self.assertEqual(ask.call_args.kwargs["model"],DEEP)
                self.assertIn(DESCRIPTION,str(ask.call_args.args[0]))
                self.assertNotIn("divorce",str(ask.call_args.args[0]))
                self.assertIn("can't see the original image",b.deliver.call_args.args[2])
                self.assertIn(DEEP,b.monitor.last_answer((11,22)))
                self.assertNotIn("Registration and airport",str(b.memory.recent((11,22),6)))
                other.assert_not_awaited()
                await b.on_message(msg(QUESTION,user=23))
                self.assertIn("attach the original image again",b.deliver.call_args.args[2])
                self.assertEqual(ask.await_count,1)
                b.clear_session_context((11,22))
                self.assertIsNone(b.recent_visual.get((11,22)))
