import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from calculator import chat_calculation, calculate_request, CalculationError
from chat_policy import chat_policy
from memory import ConversationMemory
from personality import extract_fact
from research import (ResearchSettings, ResearchClient, Source, auto_research,
                      select_sources, query_variants, grounded_reply,
                      research_messages, check_answer, research_response, UNAVAILABLE)

QUESTION = "Why might a flight from London to Iceland take longer than the return flight?"
GOOD = Source("Winds and flight duration", "https://example.gov/wind",
              "Headwinds reduce ground speed. Tailwinds increase ground speed. Winds can affect flight duration.", "web")
ERUPTION = Source("Air travel disruption in Iceland", "https://example.org/volcano",
                  "Flights from London to Iceland were cancelled after the eruption in 2010.", "Wikipedia")
FORUM = Source("London Iceland flight times", "https://reddit.com/r/flights",
               "Why does my flight from London to Iceland take longer than the return flight?", "web")


class PercentTests(unittest.TestCase):
    def test_percentages_exact(self):
        for question, answer in [
            ("Dave, what is 17.5% of 2400?", "420"),
            ("20 percent of 80", "16"),
            ("25 per cent of 200", "50"),
            ("30 is what percentage of 200?", "15%"),
            ("What percentage is 30 of 200?", "15%"),
            ("Increase 100 by 15%", "115"),
            ("decrease 100 by 15%", "85"),
            ("17 % 5", "2"),
        ]:
            self.assertIn("**" + answer + "**", chat_calculation(question))
            self.assertEqual(calculate_request(question.removeprefix("Dave, ")), answer)
        self.assertIn("zero", chat_calculation("30 is what percentage of 0?"))

    def test_no_partial_or_unsafe_calculations(self):
        for question in ["20% of 80 plus food", "20% of __import__('os')", "20% of 80 or 120?"]:
            self.assertIsNone(chat_calculation(question))
            with self.assertRaises(CalculationError):
                calculate_request(question)


class Research31Tests(unittest.IsolatedAsyncioTestCase):
    def test_search_routing(self):
        settings = ResearchSettings(mode="auto")
        for text in [QUESTION, "How many moons does Mars have?", "How many people lived in London in 2025?"]:
            self.assertTrue(auto_research(settings, text, chat_policy(text)), text)
        for text in ["What's 17.5% of 2400?", "What is my favourite aircraft?",
                     "Why am I feeling tired?", "What do you think of my game?",
                     "Actually, that's wrong", "Dave, what about that?", "Imagine why dragons fly?"]:
            self.assertFalse(auto_research(settings, text, chat_policy(text)), text)

    def test_rewrite_rank_and_ground(self):
        self.assertIn("headwinds", query_variants(QUESTION)[0])
        self.assertEqual(query_variants("my password is foo"), [])
        self.assertEqual(select_sources(QUESTION, [ERUPTION, FORUM, GOOD]), [GOOD])
        self.assertEqual(select_sources(QUESTION, [ERUPTION, FORUM]), [])
        messages, evidence = research_messages(QUESTION, [GOOD], 4096)
        self.assertIn("friendly British mate", messages[0]["content"])
        self.assertEqual(check_answer("Headwinds reduce ground speed. [1]", evidence, QUESTION)[0], [1])
        for invalid in ["Headwinds increase ground speed. [1]", "Headwinds reduce ground speed by 99 knots. [1]",
                        "Headwinds reduce ground speed. London is huge. [1]", "Flights take longer in 2010. [1]"]:
            self.assertIsNone(check_answer(invalid, evidence, QUESTION)[0], invalid)
        self.assertEqual(grounded_reply(None, [ERUPTION, FORUM], 650, QUESTION), UNAVAILABLE)
        reply = grounded_reply(None, [GOOD], 650, QUESTION)
        self.assertIn(GOOD.url, reply)
        self.assertNotIn("2010", reply)

    async def test_bounded_rewrite_retry_and_pipeline(self):
        client = ResearchClient(ResearchSettings(mode="auto", wikipedia=False, brave_key="secret", requests_per_minute=2))
        client._brave = AsyncMock(side_effect=[[ERUPTION, FORUM], [GOOD]])
        ask = AsyncMock(return_value="Headwinds reduce ground speed. [1]")
        with self.assertLogs("research", level="INFO") as logs:
            reply = await research_response(client, None, QUESTION, ask, 4096, 650)
        self.assertIn(GOOD.url, reply)
        self.assertEqual(client._brave.await_count, 2)
        self.assertEqual(ask.await_count, 1)
        self.assertIn("retry=True", str(logs.output))
        self.assertNotIn("secret", str(logs.output))
        self.assertNotIn("Iceland", str(logs.output))
        self.assertEqual(await client.search(None, QUESTION), [GOOD])
        self.assertEqual(client.cache_hits, 1)


class Memory31Tests(unittest.TestCase):
    def test_factual_and_corrected_profile_context(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = ConversationMemory(Path(directory) / "memory.db")
            memory.initialize()
            key = (1, 2)
            memory.set_profile(key, True)
            memory.remember(key, "favourite_aircraft", "A321")
            memory.append(key, "My favourite aircraft is the A320", "You like the A320")
            memory.append(key, "How long is a flight to Iceland?", "5000 miles")
            memory.append((1, 3), "Iceland flight", "Other person private")
            pairs, users = memory.prompt_history(key, "Iceland flight", 8, factual=True, profile_enabled=True)
            self.assertEqual(pairs, [])
            self.assertEqual(users, ["How long is a flight to Iceland?"])
            pairs, users = memory.prompt_history(key, "favourite aircraft", 8, profile_enabled=True)
            self.assertEqual(pairs, [])
            self.assertEqual(memory.facts(key)["favourite_aircraft"], "A321")
            self.assertEqual(extract_fact("Actually, my favourite aircraft is the A350"),
                             ("favourite_aircraft", "the A350"))
            self.assertIsNone(extract_fact("I like Airbus but not Boeing"))
            self.assertFalse(chat_policy(QUESTION).use_history)
