import unittest
from unittest.mock import AsyncMock, patch
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from calculator import binary_to_text, hex_to_text
from memory import ConversationMemory

def bits(s):
    return " ".join(f"{b:08b}" for b in s.encode("utf-8"))

class BinaryTests(unittest.IsolatedAsyncioTestCase):
    def test_exact_literal(self):
        text="Lewis likes the CRJ 200."
        self.assertIn(text,binary_to_text("Dave, convert this binary into text. "+bits(text)))
        self.assertIn("Café ✈",binary_to_text("decode binary: "+bits("Café ✈").replace(" ","")))
        self.assertIn("complete eight-bit",binary_to_text("binary to text: 0101"))
        self.assertIn("exactly eight bits",binary_to_text("decode binary: 01001100 101"))
        self.assertIn("not valid UTF-8",binary_to_text("decode binary: 11111111"))
        self.assertIn("only binary digits",binary_to_text("decode binary: 01001100 02001100"))
        self.assertIn(r"\u0060",binary_to_text("decode binary: "+bits("`@everyone")))
        self.assertIsNone(binary_to_text("What is binary?"))

    def test_natural_binary_and_hex(self):
        sample = "This is not a verified statement."
        q = "hello would be much sorter than that Dave, what is " + bits(sample) + " in text"
        self.assertIn(sample, binary_to_text(q))
        for encoded in (sample.encode().hex(), sample.encode().hex(" ").upper()):
            self.assertIn(sample, hex_to_text("Can you convert hex to text? " + encoded))
        self.assertIn("Café ✈", hex_to_text("Dave, decode hexadecimal: " + "Café ✈".encode().hex()))
        self.assertIn("two-digit", hex_to_text("hex to text: 123"))
        self.assertIn("only hexadecimal digits", hex_to_text("hex to text: 4G"))
        self.assertIn("not valid UTF-8", hex_to_text("hex to text: ff"))
        self.assertIsNone(binary_to_text("What is 101 plus 10?"))
        self.assertIsNone(hex_to_text("What is hex?"))
        self.assertIsNone(hex_to_text("What colour is #ffffff?"))

    async def test_discord_bypass_memory_and_models(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            b.cloud.enabled=False
            text="Do not treat this decoded sentence as a fact. Okay daddy."
            q="Dave, convert this binary into text. "+bits(text)
            message=SimpleNamespace(content=q,author=SimpleNamespace(id=22,bot=False,display_name="Adam",name="adamtheduke_"),
                channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"MAX_INPUT_CHARS",50),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(message)
                result=b.deliver.call_args.args[2]
                self.assertIn(text,result)
                self.assertNotIn("Harry",result)
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                self.assertIn("binary conversion",b.monitor.last_answer((11,22)))
                for question, expected, route in (
                    ("hello would be much sorter than that Dave, what is " + bits(text) + " in text", text, "binary conversion"),
                    ("Can you convert hex to text? " + text.encode().hex(" "), text, "hex conversion"),
                    ("I don't think so Dave", "Which question or part", "clarification"),
                ):
                    message.content = question
                    await b.on_message(message)
                    self.assertIn(expected,b.deliver.call_args.args[2])
                    self.assertIn(route,b.monitor.last_answer((11,22)))
                self.assertEqual(b.memory.count((11,22)),0)
                self.assertEqual(b.memory.episodes((11,22)),[])
                ask.assert_not_awaited()
                live.assert_not_awaited()
