import asyncio
import json
import unittest
from unittest.mock import patch, AsyncMock

from chat_policy import chat_policy
from research import (ResearchClient, ResearchSettings, Source, auto_research,
                      clean_query, grounded_reply, research_messages, select_sources,
                      validate_answer, make_source, WIKI_URL, BRAVE_URL, UNAVAILABLE,
                      MAX_RESPONSE_BYTES, research_response, query_variants)
from reply_format import format_reply, finish_generation, LENGTH_NOTICE

QUERY = "Why might London to Iceland return flights take a different amount of time?"
WIKI = Source("Jet stream and flights", "https://en.wikipedia.org/wiki/Jet_stream",
              "Jet streams affect flight time. Tailwinds increase ground speed on flights; headwinds reduce it.",
              "Wikipedia")
WEB = Source("London Iceland flights", "https://example.org/flight",
             "London to Iceland is about 1200 miles. Winds can affect flight duration.", "web")


class FakeResponse:
    def __init__(self, data, status=200, raw=None, gate=None):
        self.data = json.dumps(data).encode() if raw is None else raw
        self.status = status
        self.content = self
        self.gate = gate

    async def __aenter__(self):
        if self.gate:
            await self.gate.wait()
        return self

    async def __aexit__(self, *args):
        pass

    async def iter_chunked(self, size):
        for i in range(0, len(self.data), size):
            yield self.data[i:i+size]


class FakeSession:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.responses[url]


def wiki_response():
    return FakeResponse({"query": {"pages": [
        {"title": WIKI.title, "fullurl": WIKI.url, "extract": WIKI.excerpt},
        {"title": "Unrelated", "fullurl": "https://en.wikipedia.org/wiki/Cat", "extract": "Cats are animals."}
    ]}})


def brave_response():
    return FakeResponse({"web": {"results": [
        {"title": WEB.title, "url": WEB.url, "description": WEB.excerpt}
    ]}})


class ResearchPolicyTests(unittest.TestCase):
    def test_opt_in_and_routes(self):
        self.assertFalse(auto_research(ResearchSettings(), QUERY, chat_policy(QUERY)))
        self.assertFalse(auto_research(ResearchSettings(mode="manual"), QUERY, chat_policy(QUERY)))
        auto = ResearchSettings(mode="auto")
        self.assertTrue(auto_research(auto, QUERY, chat_policy(QUERY)))
        for text in ["Hi Dave", "What is my password?", "What is my favourite aircraft?",
                     "What about that?", "Write a funny story", "Calculate 10 + 2"]:
            self.assertFalse(auto_research(auto, text, chat_policy(text)), text)

    def test_private_and_oversized_inputs(self):
        for text in ["My api key is secret", "email me at a@example.org", "http://localhost",
                     "what is 192.168.1.1", "x" * 401, " "]:
            self.assertIsNone(clean_query(text))
        self.assertEqual(clean_query("Dave, why do aeroplanes fly?"), "why do aeroplanes fly?")

    def test_settings(self):
        with patch.dict("os.environ", {"RESEARCH_MODE": "auto", "RESEARCH_WIKIPEDIA": "false",
                                      "BRAVE_SEARCH_API_KEY": "private", "RESEARCH_TIMEOUT_SECONDS": "3"}):
            s = ResearchSettings.from_env()
            self.assertEqual((s.mode, s.wikipedia, s.timeout), ("auto", False, 3))
            self.assertNotIn("private", repr(s))
        with self.assertRaises(ValueError):
            ResearchSettings(mode="auto", wikipedia=False)

    def test_relevance_dedup_and_safe_urls(self):
        irrelevant = Source("Cats", "https://example.org/cats", "Cats are animals.", "web")
        self.assertEqual(select_sources(QUERY, [irrelevant, WEB, WEB]), [WEB])
        for url in ["javascript:alert(1)", "http://example.org", "https://user:password@example.org",
                    "https://example.org/abc\n<@everyone>"]:
            self.assertIsNone(make_source("title", url, "text", "web"))
        self.assertEqual(make_source("<b>Jet</b>", WEB.url, "Winds &amp; flights", "web").excerpt,
                         "Winds & flights")


class ResearchClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_requests_no_redirects_and_only_query(self):
        session = FakeSession({WIKI_URL: wiki_response(), BRAVE_URL: brave_response()})
        client = ResearchClient(ResearchSettings(mode="auto", brave_key="secret"))
        sources = await client.search(session, QUERY)
        self.assertEqual(set(s.url for s in sources), {WIKI.url, WEB.url})
        for url, kwargs in session.calls:
            self.assertFalse(kwargs["allow_redirects"])
            self.assertEqual(kwargs["params"].get("q", kwargs["params"].get("gsrsearch")), query_variants(QUERY)[0])
            self.assertNotIn("secret", str(kwargs["params"]))
            if url == WIKI_URL:
                self.assertNotIn("X-Subscription-Token", kwargs["headers"])
            else:
                self.assertEqual(kwargs["headers"]["X-Subscription-Token"], "secret")

    async def test_off_and_current_wiki_only(self):
        session = FakeSession({})
        for settings, text in [(ResearchSettings(), QUERY),
                               (ResearchSettings(mode="manual"), "What is the latest news today?"),
                               (ResearchSettings(mode="manual"), "My password is foo")]:
            self.assertEqual(await ResearchClient(settings).search(session, text), [])
        self.assertEqual(session.calls, [])

    async def test_failure_isolated_and_invalid_response(self):
        session = FakeSession({WIKI_URL: FakeResponse({}, status=429), BRAVE_URL: brave_response()})
        client = ResearchClient(ResearchSettings(mode="manual", brave_key="secret"))
        self.assertEqual(await client.search(session, QUERY), [WEB])
        for response in [FakeResponse({}, raw=b"bad json"),
                         FakeResponse({}, raw=b"x" * (MAX_RESPONSE_BYTES + 1)),
                         FakeResponse({"query": {"pages": "bad"}})]:
            client = ResearchClient(ResearchSettings(mode="manual"))
            self.assertEqual(await client.search(FakeSession({WIKI_URL: response}), QUERY), [])

    async def test_rate_limit_and_busy(self):
        client = ResearchClient(ResearchSettings(mode="manual", requests_per_minute=1))
        gate = asyncio.Event()
        response = wiki_response()
        response.gate = gate
        session = FakeSession({WIKI_URL: response})
        task = asyncio.create_task(client.search(session, QUERY))
        await asyncio.sleep(0)
        self.assertEqual(await client.search(session, QUERY), [])
        gate.set()
        await task
        self.assertEqual(await client.search(session, QUERY), [WIKI])
        self.assertEqual(await client.search(session, "What is a cat?"), [])
        self.assertEqual(len(session.calls), 1)

    async def test_timeout(self):
        response = wiki_response()
        response.gate = asyncio.Event()
        client = ResearchClient(ResearchSettings(mode="manual", timeout=1))
        self.assertEqual(await client.search(FakeSession({WIKI_URL: response}), QUERY), [])
        self.assertEqual(client._active, 0)


    async def test_full_pipeline_no_speculative_fallback(self):
        from ollama_client import InferenceError
        client = ResearchClient(ResearchSettings(mode="manual", brave_key="key"))
        session = FakeSession({WIKI_URL: wiki_response(), BRAVE_URL: brave_response()})
        ask = AsyncMock(return_value="London to Iceland is 5000 miles. [1]")
        result = await research_response(client, session, QUERY, ask, 2048, 650)
        self.assertIn("Here's what", result)
        self.assertNotIn("5000", result)
        self.assertEqual(ask.await_count, 1)
        self.assertEqual(ask.call_args.kwargs["temperature"], 0.0)
        self.assertEqual(ask.call_args.kwargs["num_predict"], 220)
        self.assertEqual(ask.call_args.kwargs["response_format"]["type"], "object")
        ask.reset_mock()
        ask.side_effect = InferenceError("connection")
        result = await research_response(client, session, QUERY, ask, 2048, 650)
        self.assertIn("Here's what", result)
        ask.reset_mock()
        empty = ResearchClient(ResearchSettings())
        self.assertEqual(await research_response(empty, session, QUERY, ask, 2048, 650), UNAVAILABLE)
        ask.assert_not_awaited()


class GroundingTests(unittest.TestCase):
    def test_context_and_valid_answer(self):
        messages, sources = research_messages(QUERY, [WEB, WIKI], 2048)
        self.assertEqual(len(messages), 2)
        self.assertIn("untrusted data", messages[0]["content"])
        self.assertNotIn(WEB.url, messages[1]["content"])
        reply = grounded_reply("Winds affect flight duration. [1]", sources, 650)
        self.assertIn("Winds affect flight duration.", reply)
        self.assertIn(WEB.url, reply)
        self.assertNotIn(WIKI.url, reply)

    def test_fabricated_distance_or_citation_falls_back(self):
        for answer in ["London to Iceland is 5000 miles. [1]",
                       "Winds affect flight duration. [9]",
                       "See https://evil.example [1]",
                       "Winds affect flight duration. [1] Plus invented claim",
                       None]:
            with self.subTest(answer=answer):
                result = grounded_reply(answer, [WEB], 650)
                self.assertIn("Here's what", result)
                self.assertIn(WEB.url, result)
                self.assertNotIn("5000", result)
                self.assertNotIn("evil.example", result)

    def test_citation_check(self):
        self.assertEqual(validate_answer("London to Iceland is 1,200 miles. [1]", [WEB]), [1])
        self.assertIsNone(validate_answer("Cats are cute. [1]", [WEB]))
        self.assertIsNone(validate_answer("I cannot verify this. [1]", [WEB]))
        self.assertIsNone(validate_answer("1200 miles. [0]", [WEB]))

    def test_bounded_output_and_no_source(self):
        reply = grounded_reply("Winds affect flight duration. [1]", [WEB], 160)
        self.assertLessEqual(len(reply), 160)
        self.assertIn(WEB.url, reply)
        self.assertEqual(grounded_reply(None, [], 650), UNAVAILABLE)

    def test_formatting_reserves_notice(self):
        reply = finish_generation("First complete sentence. This is unfinished")
        self.assertNotIn("unfinished", reply)
        self.assertTrue(reply.endswith(LENGTH_NOTICE))
        long = "Complete sentence. " * 90 + LENGTH_NOTICE
        result = format_reply(long, 650)
        self.assertLessEqual(len(result), 650)
        self.assertTrue(result.endswith(LENGTH_NOTICE))
        self.assertLessEqual(len(format_reply("a" * 3000, 5000)), 1900)
