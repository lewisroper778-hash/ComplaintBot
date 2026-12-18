"""Regression coverage for the reported 3.1 research fallback."""
import unittest
from unittest.mock import AsyncMock

from research import (Source, check_answer, grounded_reply, research_response,
                      research_messages, select_sources, UNAVAILABLE)

QUESTION = "Why do flight times differ depending on the direction of travel?"
# User-provided Discord screenshot; additional sources are synthetic fixtures.
WIND = Source("Why flight time changes by direction", "https://example.org/direction",
              "These high-altitude winds can add or subtract significant time from your flight depending on which direction you're traveling.",
              "web")
SPEED = Source("Ground speed and wind", "https://example.gov/wind",
               "Headwinds reduce ground speed. Tailwinds increase ground speed.", "web")
IRRELEVANT = Source("Volcano", "https://example.org/volcano",
                    "Flights were cancelled after the eruption in 2010.", "web")


class SynthesisTests(unittest.TestCase):
    def test_paraphrase_of_reported_excerpt(self):
        answer = "High-altitude winds can increase or reduce flight time depending on the direction of travel. [1]"
        self.assertEqual(check_answer(answer, [WIND], QUESTION), ([1], "accepted"))
        self.assertTrue(grounded_reply(answer, [WIND], 650, QUESTION).startswith(answer))

    def test_combines_complementary_sources(self):
        first = "High-altitude winds can increase or reduce flight time depending on the direction of travel."
        second = "Headwinds lower speed over the ground, while tailwinds boost ground speed."
        for answer in [first + " [1] " + second + " [2]",
                       first + " " + second + " [1, 2]",
                       first + " " + second.rstrip(".") + " [1][2]."]:
            with self.subTest(answer=answer):
                self.assertEqual(check_answer(answer, [WIND, SPEED], QUESTION)[0], [1, 2])
                rendered = grounded_reply(answer, [WIND, SPEED], 650, QUESTION)
                self.assertIn(WIND.url, rendered)
                self.assertIn(SPEED.url, rendered)
                self.assertFalse(rendered.startswith("Here's what"))

    def test_missing_citation_recovery_is_narrow(self):
        recovered = grounded_reply("Headwinds reduce ground speed.", [SPEED], 650, QUESTION)
        self.assertTrue(recovered.startswith("Headwinds reduce ground speed. [1]"))
        for answer in ["Headwinds increase ground speed.", "Headwinds reduce ground speed by 99 knots.",
                       "Headwinds reduce ground speed. [9]", "Headwinds reduce ground speed. Cats are clever."]:
            result = grounded_reply(answer, [SPEED], 650, QUESTION)
            self.assertTrue(result.startswith("Here's what"))
            self.assertNotIn("99 knots", result)
            self.assertNotIn("[9]", result)
            self.assertNotIn("Cats", result)

    def test_unsupported_claims_remain_rejected(self):
        for answer in ["Headwinds increase ground speed. [2]",
                       "Tailwinds reduce ground speed. [2]",
                       "Headwinds reduce ground speed by 99 knots. [2]",
                       "Headwinds do not reduce ground speed. [2]",
                       "Headwinds reduce ground speed. London is huge. [1, 2]",
                       "Headwinds reduce ground speed. [1]",
                       "Headwinds reduce ground speed. [2] A cat is cute.",
                       "High-altitude winds affect flight time. [9]",
                       "Go to https://fake.example [1]"]:
            with self.subTest(answer=answer):
                self.assertIsNone(check_answer(answer, [WIND, SPEED], QUESTION)[0])
        self.assertIsNone(check_answer("Headwinds reduce ground speed. [1]", [IRRELEVANT], QUESTION)[0])

    def test_fallback_uses_relevant_evidence_not_model_text(self):
        result = grounded_reply("Nonsense [9]", [WIND, SPEED, IRRELEVANT], 650, QUESTION)
        self.assertTrue(result.startswith("Here's what"))
        self.assertIn(WIND.url, result)
        self.assertIn(SPEED.url, result)
        self.assertNotIn(IRRELEVANT.url, result)
        self.assertNotIn("Nonsense", result)
        self.assertEqual(grounded_reply(None, [IRRELEVANT], 650, QUESTION), UNAVAILABLE)
        for limit in [120, 160, 250, 650]:
            self.assertLessEqual(len(grounded_reply(None, [WIND, SPEED], limit, QUESTION)), limit)

    def test_source_diversity_and_prompt(self):
        duplicate = Source("Same text", "https://mirror.example/wind", SPEED.excerpt, "web")
        selected = select_sources(QUESTION, [SPEED, duplicate, WIND, IRRELEVANT])
        self.assertEqual(set(s.url for s in selected), {SPEED.url, WIND.url})
        messages, evidence = research_messages(QUESTION, selected, 4096)
        self.assertIn("Combine complementary facts", messages[0]["content"])
        self.assertEqual(len(evidence), 2)


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_inference_on_actual_question(self):
        client = AsyncMock()
        client.search.return_value = [WIND, SPEED]
        ask = AsyncMock(return_value="Headwinds lower speed over the ground. Tailwinds boost ground speed. [2]")
        result = await research_response(client, None, QUESTION, ask, 4096, 650)
        self.assertTrue(result.startswith("Headwinds lower speed"))
        self.assertIn(SPEED.url, result)
        self.assertEqual(ask.await_count, 1)
        self.assertEqual(client.search.await_count, 1)
