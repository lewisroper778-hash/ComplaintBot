import json
import unittest
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from translation import translation_request, translation_hints, translate_local, needs_review
from memory import ConversationMemory
from ollama_client import InferenceError

QWEN="qwen3.5:2b"
NEMOTRON="nemotron-3.5-bolt:e2b"
SOURCE="Hann ræður ferðinni."
REQUEST=translation_request("translate from Icelandic to English: "+SOURCE)
DRAFT=json.dumps({"translation":"He rules the journey."})
REVISED=json.dumps({"translation":"He calls the shots."})

class ReviewTranslationTests(unittest.IsolatedAsyncioTestCase):
    async def test_review_gets_source_and_glossary(self):
        self.assertTrue(needs_review(REQUEST))
        self.assertIn("call the shots",translation_hints(REQUEST)[0])
        self.assertTrue(needs_review(translation_request("translate to English: Hann ræður ferðinni.")))
        self.assertFalse(needs_review(translation_request("translate hello into French")))
        ask=AsyncMock(side_effect=[DRAFT,REVISED])
        models=[]
        result=await translate_local(ask,REQUEST,QWEN,review_model=NEMOTRON,can_review=AsyncMock(return_value=True),reviewed_models=models)
        self.assertIn("He calls the shots.",result)
        self.assertIn("second-model review",result)
        self.assertEqual(models,[NEMOTRON])
        self.assertEqual([c.kwargs["model"] for c in ask.call_args_list],[QWEN,NEMOTRON])
        data=json.loads(ask.call_args.args[0][1]["content"])
        self.assertEqual(data["text"],SOURCE)
        self.assertEqual(data["unverified_draft"],"He rules the journey.")
        self.assertIn("independent second translator",ask.call_args.args[0][0]["content"])
        self.assertTrue(any("Do not omit" in hint for hint in translation_hints(translation_request("translate from Icelandic to English: Hann er graður."))))

    async def test_unavailable_and_failure_fallback(self):
        ask=AsyncMock(return_value=DRAFT)
        result=await translate_local(ask,REQUEST,QWEN,review_model=NEMOTRON,can_review=AsyncMock(return_value=False))
        self.assertIn("single-model estimate",result)
        ask.assert_awaited_once()
        ask=AsyncMock(side_effect=[DRAFT,InferenceError("memory")])
        result=await translate_local(ask,REQUEST,QWEN,review_model=NEMOTRON,can_review=AsyncMock(return_value=True))
        self.assertIn("He rules the journey.",result)
        self.assertIn("review unavailable",result)

    async def test_discord_models_sequential_and_no_memory(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.ai=SimpleNamespace(resident_models=(QWEN,NEMOTRON),loaded_models=AsyncMock(return_value={QWEN,NEMOTRON}),_admitted=0)
            b.session=object()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content="Dave, translate from Icelandic to English: "+SOURCE,author=SimpleNamespace(id=22,bot=False,display_name="Lew",name="lew"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"OLLAMA_MODEL",NEMOTRON),patch.object(bot,"host_available_mib",return_value=1300),patch.object(bot,"ask_ollama",AsyncMock(side_effect=[DRAFT,REVISED])) as ask:
                await b.on_message(m)
                self.assertIn("He calls the shots.",b.deliver.call_args.args[2])
                self.assertIn(QWEN+" → "+NEMOTRON,b.monitor.last_answer((11,22)))
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(ask.await_count,2)
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"OLLAMA_MODEL",NEMOTRON),patch.object(bot,"host_available_mib",return_value=600),patch.object(bot,"ask_ollama",AsyncMock(return_value=DRAFT)) as ask:
                await b.on_message(m)
                self.assertIn("single-model estimate",b.deliver.call_args.args[2])
                ask.assert_awaited_once()
