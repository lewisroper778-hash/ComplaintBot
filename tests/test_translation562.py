import json
import unittest
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from translation import translation_request, translate_local
from memory import ConversationMemory

class TranslateTests(unittest.IsolatedAsyncioTestCase):
    def test_request(self):
        for q in ("Dave, translate hello into French", "Can you translate to French: hello", "How do you say hello in French?"):
            self.assertEqual(translation_request(q)["target"],"French")
            self.assertEqual(translation_request(q)["text"],"hello")
        self.assertEqual(translation_request("translate from French to English: Bonjour")["source"],"French")
        self.assertEqual(translation_request("translate 'good morning' into Brazilian Portuguese")["text"],"good morning")
        self.assertIsNone(translation_request("what is French culture?"))
        self.assertIsNone(translation_request("convert hex to text: 48"))

    async def test_isolated_prompt(self):
        ask=AsyncMock(return_value=json.dumps({"translation":"Bonjour ` @everyone"}))
        request=translation_request("translate hello into French")
        result=await translate_local(ask,request,"qwen3.5:2b")
        self.assertIn("Bonjour",result)
        self.assertIn(r"\u0060",result)
        self.assertEqual(ask.call_args.kwargs["model"],"qwen3.5:2b")
        self.assertEqual(json.loads(ask.call_args.args[0][1]["content"]),request)
        ask.return_value="not JSON"
        self.assertIn("couldn't produce",await translate_local(ask,request,"qwen3.5:2b"))
        ask.reset_mock()
        self.assertIn("600",await translate_local(ask,{**request,"text":"x"*601},"qwen3.5:2b"))
        ask.assert_not_awaited()

    async def test_discord_local_no_personality_or_memory(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.ai=SimpleNamespace(resident_models=("nemotron-3.5-bolt:e2b","qwen3.5:2b"))
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            b.cloud.enabled=False
            m=SimpleNamespace(content="Dave, translate hello into French",author=SimpleNamespace(id=22,bot=False,display_name="Adam",name="adamtheduke_"),channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"host_available_mib",return_value=2048),patch.object(bot,"ask_ollama",AsyncMock(return_value='{"translation":"Bonjour"}')) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(m)
                result=b.deliver.call_args.args[2]
                self.assertIn("Bonjour",result)
                self.assertNotIn("Daddy",result)
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                self.assertIn("local translation",b.monitor.last_answer((11,22)))
                self.assertEqual(ask.call_args.kwargs["model"],"qwen3.5:2b")
                live.assert_not_awaited()
