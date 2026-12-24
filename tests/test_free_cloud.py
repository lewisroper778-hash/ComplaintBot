import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cloud_client import FreeCloud, MODEL, URL, public_question

GOOD = "Compare algebra and geometry in detail."
ANSWER = {"model": MODEL, "choices": [{"finish_reason": "stop",
    "message": {"content": "They are different branches of mathematics."}}], "usage": {"cost": 0}}


class Response:
    def __init__(self, status, body):
        self.status = status
        self.body = json.dumps(body).encode()
        self.content = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def iter_chunked(self, size):
        yield self.body[:10]
        yield self.body[10:]


class Session:
    def __init__(self, status=200, body=None):
        self.calls = []
        self.response = Response(status, ANSWER if body is None else body)

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class CloudTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "quota.db"
        self.clock = lambda: 100000
        self.env = patch.dict("os.environ", {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def client(self, limit=50):
        return FreeCloud(key="fake-key", quota_path=self.path, daily_limit=limit, clock=self.clock)

    def test_screen_standalone_questions_only(self):
        self.assertEqual(public_question(GOOD), GOOD)
        self.assertEqual(public_question("Dave, can you " + GOOD), GOOD)
        for q in ("Compare my private algebra exam", "Explain physics to Lewis",
                  "Compare algebra to this https://example.com", "What about that equation?",
                  "Explain SQL with API key secret", "Explain physics 192.168.1.2",
                  "Explain the probability my friend wins", "I like algebra", "hi mate"):
            self.assertIsNone(public_question(q), q)

    async def test_free_request_and_no_context(self):
        client, session = self.client(), Session()
        self.assertTrue(await client.answer(session, GOOD))
        url, call = session.calls[0]
        self.assertEqual(url, URL)
        self.assertFalse(call["allow_redirects"])
        payload = call["json"]
        self.assertEqual(payload["model"], MODEL)
        self.assertEqual(payload["provider"], {
            "allow_fallbacks": False, "require_parameters": True,
            "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}})
        self.assertEqual(len(payload["messages"]), 2)
        self.assertEqual(payload["messages"][-1]["content"], GOOD)
        self.assertNotIn("tools", payload)

    async def test_quota_persists_failed_attempts(self):
        first = self.client(1)
        rejected = Session(503)
        self.assertIsNone(await first.answer(rejected, GOOD))
        next_session = Session()
        self.assertIsNone(await self.client(1).answer(next_session, GOOD))
        self.assertFalse(next_session.calls)
        later = FreeCloud(key="fake", quota_path=self.path, daily_limit=1, clock=lambda: 200000)
        self.assertTrue(await later.answer(next_session, GOOD))

    async def test_fail_closed_for_bad_payloads_and_no_key(self):
        for body in ({"error":"unavailable"}, {**ANSWER, "model":"paid"},
                     {**ANSWER, "usage":{"cost":0.01}},
                     {**ANSWER, "choices":[{"finish_reason":"length","message":{"content":"partial"}}]}):
            c = self.client()
            self.assertIsNone(await c.answer(Session(body=body), GOOD))
        c=FreeCloud(key="", quota_path=self.path)
        s=Session()
        self.assertIsNone(await c.answer(s, GOOD))
        self.assertFalse(s.calls)
        self.assertEqual(self.client(1000).limit, 50)

    async def test_private_images_never_sent(self):
        c, s = self.client(), Session()
        self.assertIsNone(await c.image(s,"abcdef","Describe this image."))
        self.assertIsNone(await c.image(s,"abcdef","What is my friend's name?",nonpersonal=True))
        self.assertFalse(s.calls)
        self.assertTrue(await c.image(s,"abcdef","Describe this image.",nonpersonal=True))
        self.assertEqual(s.calls[0][1]["json"]["messages"][-1]["content"][1]["image_url"]["url"],
                         "data:image/jpeg;base64,abcdef")

    async def test_rate_limit_and_private_question_no_call(self):
        c, s = self.client(), Session(429)
        self.assertIsNone(await c.answer(s, "Explain my password in algebra"))
        self.assertFalse(s.calls)
        self.assertIsNone(await c.answer(s, GOOD))
        self.assertIsNone(await c.answer(s, GOOD))
        self.assertEqual(len(s.calls), 1)
