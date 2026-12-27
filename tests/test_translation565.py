import json
import unittest
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from translation import translation_request, translate_local, needs_review
from memory import ConversationMemory

class NaturalTranslationTests(unittest.IsolatedAsyncioTestCase):
    def test_default_english(self):
        for text in ("dave translate this Hann ræður ferðinni.", "Dave, translate this: Hann ræður ferðinni.",
                     "Can you translate Hann ræður ferðinni."):
            request=translation_request(text)
            self.assertEqual(request,{"target":"English","source":"Auto-Detect","text":"Hann ræður ferðinni."})
            self.assertTrue(needs_review(request))
        self.assertEqual(translation_request("translate from Icelandic: halló")["source"],"Icelandic")
        self.assertEqual(translation_request("translate halló into French")["target"],"French")
        self.assertIsNone(translation_request("translatex"))
        self.assertIsNone(translation_request("this is normal conversation"))
        self.assertIn("error",translation_request("translate into Klingon: hello"))

    async def test_missing_payload(self):
        ask=AsyncMock()
        self.assertIn("Send me the text",await translate_local(ask,translation_request("Dave translate this"),"qwen3.5:2b"))
        ask.assert_not_awaited()

    async def test_discord_natural_phrase_routes_translator(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.ai=SimpleNamespace(resident_models=("qwen3.5:2b","nemotron-3.5-bolt:e2b"),loaded_models=AsyncMock(return_value={"qwen3.5:2b","nemotron-3.5-bolt:e2b"}),_admitted=0)
            b.session=object()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content="dave translate this Hann ræður ferðinni.",author=SimpleNamespace(id=22,bot=False,display_name="Lew",name="lew"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"OLLAMA_MODEL","nemotron-3.5-bolt:e2b"),patch.object(bot,"host_available_mib",return_value=1300),patch.object(bot,"ask_ollama",AsyncMock(side_effect=[json.dumps({"translation":"He rules the journey."}),json.dumps({"translation":"He calls the shots."})])) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(m)
                self.assertIn("He calls the shots.",b.deliver.call_args.args[2])
                self.assertIn("local translation",b.monitor.last_answer((11,22)))
                self.assertIn("qwen3.5:2b → nemotron-3.5-bolt:e2b",b.monitor.last_answer((11,22)))
                self.assertEqual(ask.await_count,2)
                live.assert_not_awaited()
                self.assertEqual(b.memory.count((11,22)),0)
