import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from long_writing import writing_request, word_count, write_to_length
from chat_policy import chat_policy
from memory import ConversationMemory

QUESTION="Dave, tell me a story about a cat in 500 words"
def prose(n):
    return " ".join(["The cat wandered through the garden quietly and found shelter."]*(n//10)+["cat"]*(n%10))

class LongWritingTests(unittest.IsolatedAsyncioTestCase):
    def test_dispatch(self):
        for q in (QUESTION,"write a 500-word story about a cat","Can you give me a 500 word narrative?"):
            self.assertEqual(writing_request(q).words,500)
            self.assertEqual(chat_policy(q).intent,"creative")
            self.assertFalse(chat_policy(q).use_history)
            self.assertGreaterEqual(chat_policy(q).num_predict,900)
        self.assertEqual(writing_request("write a 5,000-word story").words,5000)
        self.assertIsNone(writing_request("what does 500 words mean?"))
        self.assertIsNone(writing_request("write a story of 500 words or 100 words"))
        self.assertEqual(chat_policy("tell me a story about a cat").intent,"creative")

    async def test_length_recovery_and_limit(self):
        ask=AsyncMock(side_effect=["I'm afraid I can't generate a fifty-hundred-word story.",prose(500)])
        settings=dict(model="nemotron-3.5-bolt:e2b",context=4096,max_tokens=1200,timeout=15,can_continue=lambda:True)
        result=await write_to_length(writing_request(QUESTION),ask,**settings)
        self.assertEqual(word_count(result),500)
        self.assertEqual(ask.await_count,2)
        self.assertIn("integer 500",ask.call_args.args[0][-1]["content"])
        self.assertLessEqual(ask.call_args.kwargs["num_predict"],1200)
        ask.reset_mock()
        result=await write_to_length(writing_request("write a 5000-word story"),ask,**settings)
        self.assertIn("1,200",result)
        ask.assert_not_awaited()
        ask=AsyncMock(side_effect=[prose(350), " ".join(["A different ending arrived with the dawn."]*21)])
        result=await write_to_length(writing_request(QUESTION),ask,**settings)
        self.assertAlmostEqual(word_count(result),500,delta=25)
        self.assertEqual(ask.await_count,2)
        self.assertIn("350 words",ask.call_args.args[0][-1]["content"])
        # A partial/incorrect count is not claimed as success.
        ask=AsyncMock(side_effect=[prose(350),"I cannot continue it."])
        result=await write_to_length(writing_request(QUESTION),ask,**settings)
        self.assertIn("Word count: 350; requested: 500",result)

    async def test_discord_story_delivers_all_parts(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content=QUESTION,author=SimpleNamespace(id=22,bot=False,name="adamtheduke_",display_name="Adam"),
                              channel=SimpleNamespace(id=11,typing=typing,send=AsyncMock(return_value=SimpleNamespace(id=778))),
                              reference=None,webhook_id=None,attachments=[],reply=AsyncMock(return_value=SimpleNamespace(id=777)))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"host_available_mib",return_value=1024),patch.object(bot,"ask_ollama",AsyncMock(return_value=prose(500))) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(m)
                parts=[m.reply.call_args.args[0]]+[c.args[0] for c in m.channel.send.call_args_list]
                self.assertGreater(len(parts),1)
                self.assertEqual(word_count(" ".join(parts)),500)
                self.assertTrue(all(len(p)<=bot.MESSAGE_CHARS for p in parts))
                self.assertNotIn("Daddy"," ".join(parts))
                self.assertIn("long-form writing",b.monitor.last_answer((11,22)))
                ask.assert_awaited_once()
                live.assert_not_awaited()
