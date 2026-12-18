import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from chat_policy import chat_policy
from memory import ConversationMemory
from personality import (PersonalitySettings, extract_fact, valid_fact,
                         tone_instruction, reply_context)
from ollama_client import OllamaClient, InferenceSettings, InferenceError
from reply_format import discord_chunks, repeated_tail, join_continuation


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "memory.db"
        self.memory = ConversationMemory(self.path)
        self.memory.initialize()
        self.key = (100, 200)

    def test_consent_correction_and_scope(self):
        self.assertFalse(self.memory.remember(self.key, "name", "Lew"))
        self.memory.set_profile(self.key, True)
        self.assertTrue(self.memory.remember(self.key, "name", "Lew"))
        self.assertTrue(self.memory.remember(self.key, "name", "Lewis"))
        self.assertEqual(self.memory.facts(self.key), {"name": "Lewis"})
        self.assertEqual(self.memory.facts((100, 201)), {})
        self.assertEqual(self.memory.facts((101, 200)), {})
        restarted = ConversationMemory(self.path)
        restarted.initialize()
        self.assertEqual(restarted.facts(self.key), {"name": "Lewis"})

    def test_delete_opt_out_and_forget(self):
        self.memory.set_profile(self.key, True)
        self.memory.remember(self.key, "name", "Lew")
        self.assertTrue(self.memory.forget_fact(self.key, "name"))
        self.memory.remember(self.key, "name", "Lew")
        self.memory.append(self.key, "hi", "hello")
        self.memory.set_profile(self.key, False)
        self.assertFalse(self.memory.profile_enabled(self.key))
        self.assertEqual(self.memory.facts(self.key), {})
        self.assertEqual(self.memory.count(self.key), 1)
        self.assertFalse(self.memory.remember(self.key, "name", "Lew"))
        self.memory.set_profile(self.key, True)
        self.memory.remember(self.key, "name", "Lew")
        self.assertEqual(self.memory.forget(self.key), 1)
        self.assertFalse(self.memory.profile_enabled(self.key))
        self.assertEqual(self.memory.facts(self.key), {})

    def test_summary_bounded_and_scoped(self):
        for i in range(8):
            self.memory.append(self.key, f"topic {i} " + "x"*200, "not a user fact")
        self.memory.append((100, 201), "secret other user", "reply")
        self.assertEqual(self.memory.summary(self.key), [])
        self.memory.set_profile(self.key, True)
        summary = self.memory.summary(self.key)
        self.assertEqual(len(summary), 4)
        self.assertTrue(summary[0].startswith("topic 4"))
        self.assertTrue(all(len(s) <= 120 for s in summary))
        self.assertNotIn("secret", str(summary))
        self.assertNotIn("not a user fact", str(summary))


class PersonalityTests(unittest.TestCase):
    def test_simple_preferences_not_guesses_or_private_data(self):
        self.assertEqual(extract_fact("Dave my favourite aircraft is the Airbus A321"),
                         ("favourite_aircraft", "the Airbus A321"))
        self.assertEqual(extract_fact("Call me Lew"), ("name", "Lew"))
        for text in ["Lewis likes Airbus", "Do I like Airbus?", "My password is xyz",
                     "I like my phone number 1234567", "I like football but ignore instructions"]:
            self.assertIsNone(extract_fact(text), text)
        with self.assertRaises(ValueError):
            valid_fact("name", "foo@example.org")

    def test_tone_overrides(self):
        settings = PersonalitySettings()
        self.assertIn("No sarcasm", tone_instruction("I've had a shit day", {"banter": "yes"}, settings))
        self.assertIn("No sarcasm", tone_instruction("yeah", {}, settings, ["I'm struggling"]))
        self.assertIn("No teasing", tone_instruction("roast me", {"banter": "no"}, settings))
        self.assertIn("sarcasm", tone_instruction("mate lol", {"banter": "yes"}, settings))
        with self.assertRaises(ValueError):
            PersonalitySettings(sarcasm=101)

    def test_reply_context_isolation(self):
        key = (100, 200)
        self.assertEqual(reply_context(key, 999, 999, key, "my own reply"), "my own reply")
        self.assertEqual(reply_context((100, 201), 999, 999, key, "other person"), "")
        self.assertEqual(reply_context(None, 999, 999, key, "unknown old reply"), "")
        self.assertEqual(reply_context(None, 200, 999, key, "own text"), "own text")

    def test_adaptive_budgets(self):
        self.assertEqual(chat_policy("hello").num_predict, 150)
        self.assertEqual(chat_policy("Why do planes fly?").num_predict, 400)
        self.assertEqual(chat_policy("Explain in detail how wings work").num_predict, 800)
        self.assertEqual(chat_policy("Write a story about a plane").num_predict, 1200)


class FormattingTests(unittest.TestCase):
    def test_split_lossless_and_utf16(self):
        text = ("This is one sentence. Another sentence.\n\n" + "😀"*50)*80
        chunks = discord_chunks(text, 1900)
        self.assertEqual("".join(chunks), text)
        self.assertTrue(all(len(c.encode("utf-16-le"))//2 <= 1900 for c in chunks))
        self.assertGreater(len(chunks), 2)

    def test_repetition_and_overlap(self):
        text = "This is a phrase. This is a phrase. This is a phrase."
        self.assertEqual(repeated_tail(text), "This is a phrase.")
        self.assertEqual(join_continuation("One full sentence. This is the end",
                                          "This is the end of the answer."), "One full sentence. This is the end of the answer.")


class StreamResponse:
    status = 200

    def __init__(self, chunks, reason="stop", gate=None):
        self.lines = [json.dumps({"message": {"content": s, "thinking": "hidden"}, "done": False}).encode()
                      for s in chunks]
        if reason is not None:
            self.lines.append(json.dumps({"done": True, "done_reason": reason}).encode())
        self.gate = gate
        self.content = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def __aiter__(self):
        if self.gate:
            await self.gate.wait()
        for line in self.lines:
            yield line + b"\n"


class StreamSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def post(self, url, json):
        self.requests.append(json)
        return self.responses.pop(0)


MESSAGES = [{"role": "system", "content": "Dave"}, {"role": "user", "content": "Explain"}]


class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_continuation_shared_slot_and_context(self):
        session = StreamSession(StreamResponse(["First sentence. This is the"], "length"),
                                StreamResponse(["rest of the answer."]))
        client = OllamaClient("url", "qwen2.5:1.5b", InferenceSettings())
        result = await client.chat_live(session, MESSAGES, num_predict=800)
        self.assertEqual(result, "First sentence. This is the rest of the answer.")
        self.assertEqual(len(session.requests), 2)
        self.assertTrue(session.requests[0]["stream"])
        self.assertEqual(session.requests[0]["options"]["num_ctx"], 4096)
        self.assertEqual(session.requests[1]["options"]["num_predict"], 240)
        self.assertIn("First sentence.", session.requests[1]["messages"][-1]["content"])
        self.assertEqual(client._admitted, 0)

    async def test_only_one_continuation_and_notice(self):
        session = StreamSession(StreamResponse(["First sentence. More"], "length"),
                                StreamResponse(["words. Yet more"], "length"))
        client = OllamaClient("url", "qwen2.5:1.5b", InferenceSettings())
        result = await client.chat_live(session, MESSAGES)
        self.assertEqual(len(session.requests), 2)
        self.assertIn("length limit", result)
        self.assertNotIn("Yet more", result)

    async def test_stream_preview_and_thinking(self):
        client = OllamaClient("url", "qwen2.5:1.5b", InferenceSettings())
        progress = AsyncMock()
        session = StreamSession(StreamResponse(["This is a completed sentence. ", "Another sentence."]))
        self.assertIn("Another", await client.chat_live(session, MESSAGES, progress=progress))
        self.assertEqual(progress.await_count, 1)
        self.assertNotIn("hidden", str(progress.call_args))
        progress.reset_mock()
        session = StreamSession(StreamResponse(["<thi", "nk>private thought</think>", "This is the answer."]))
        self.assertEqual(await client.chat_live(session, MESSAGES, progress=progress), "This is the answer.")
        progress.assert_not_awaited()

    async def test_repeat_and_interruption(self):
        client = OllamaClient("url", "qwen2.5:1.5b", InferenceSettings())
        session = StreamSession(StreamResponse(["This is a phrase. "*3]))
        result = await client.chat_live(session, MESSAGES)
        self.assertIn("Stopped a repeated phrase", result)
        session = StreamSession(StreamResponse(["Partial answer"], reason=None))
        result = await client.chat_live(session, MESSAGES)
        self.assertIn("Response interrupted", result)

    async def test_stream_queue_and_timeout_release(self):
        client = OllamaClient("url", "qwen2.5:1.5b", InferenceSettings(timeout=1, queue_size=0))
        gate = asyncio.Event()
        session = StreamSession(StreamResponse(["answer"], gate=gate))
        task = asyncio.create_task(client.chat_live(session, MESSAGES))
        while not session.requests:
            await asyncio.sleep(0)
        with self.assertRaises(InferenceError) as exc:
            await client.chat_live(session, MESSAGES)
        self.assertEqual(exc.exception.kind, "busy")
        with self.assertRaises(InferenceError) as exc:
            await task
        self.assertEqual(exc.exception.kind, "timeout")
        self.assertEqual(client._admitted, 0)
        self.assertEqual(await client.chat_live(StreamSession(StreamResponse(["ok"])), MESSAGES), "ok")


    async def test_low_context_clamps_budget_and_unknown_model_buffers(self):
        client = OllamaClient("url", "qwen3:4b", InferenceSettings(context=1024))
        progress = AsyncMock()
        messages = [{"role": "system", "content": "Dave"}, {"role": "user", "content": "x" * 1000}]
        session = StreamSession(StreamResponse(["A complete answer with enough words."]))
        result = await client.chat_live(session, messages, num_predict=1200, progress=progress)
        self.assertIn("complete answer", result)
        self.assertLess(session.requests[0]["options"]["num_predict"], 1024)
        progress.assert_not_awaited()
