import unittest
from fractions import Fraction

from calculator import CalculationError, calculate, chat_calculation
from chat_policy import chat_policy, followup

PASSENGERS = (
    "An aircraft has 180 passengers. At the first stop, 45 get off and 27 get on. "
    "At the second stop, half the passengers get off and 19 get on. "
    "How many passengers remain? Show your calculation briefly."
)


class CalculatorTests(unittest.TestCase):
    def test_exact_arithmetic(self):
        for expr, expected in [
            ("(180 - 45 + 27) / 2 + 19", 100),
            ("0.1 + 0.2", Fraction(3, 10)),
            ("1/3", Fraction(1, 3)),
            ("-2 * (3 + 4)", -14),
            ("17 % 5", 2),
            ("8 ÷ 2 × 3", 12),
        ]:
            with self.subTest(expr=expr):
                self.assertEqual(calculate(expr), expected)

    def test_rejects_code_and_unbounded_or_unsupported_ops(self):
        for expr in ["__import__('os')", "open('/data/memory.db')", "1; 2",
                     "[1]", "1e100", "2**100", "9//2", "1/0", "1%0",
                     "1+" * 200 + "1", "9" * 21, "99999999999999999999*" * 3 + "9"]:
            with self.subTest(expr=expr), self.assertRaises(CalculationError):
                calculate(expr)

    def test_passenger_regression(self):
        answer = chat_calculation(PASSENGERS)
        self.assertIn("162", answer)
        self.assertIn("**100 passengers remain.**", answer)
        self.assertEqual(chat_calculation("Dave, " + PASSENGERS), answer)

    def test_other_passenger_problem_and_ambiguous_inputs(self):
        self.assertIn("**71 passengers remain.**", chat_calculation(
            PASSENGERS.replace("180", "100").replace("45", "20").replace("27", "24")))
        for question in [
            PASSENGERS.replace("45", "181"),
            PASSENGERS.replace("180", "179"),
            PASSENGERS.replace("19 get on", "19 get on and 5 are crew"),
            PASSENGERS + " Also add 4 more passengers.",
        ]:
            self.assertIsNone(chat_calculation(question))

    def test_chat_expression_and_nonmath(self):
        self.assertIn("**100**", chat_calculation("Dave, calculate (180-45+27)/2+19"))
        self.assertEqual(chat_calculation("1/0"), "You can't divide by zero.")
        self.assertIsNone(chat_calculation("My favourite aircraft is the A321"))
        self.assertIsNone(chat_calculation("Tell me about flight 2-3"))


class PolicyTests(unittest.TestCase):
    def test_math_is_deterministic_and_excludes_stale_history(self):
        policy = chat_policy(PASSENGERS)
        self.assertEqual(policy.temperature, 0)
        self.assertFalse(policy.use_history)
        self.assertTrue(chat_policy("And how many if 5 more get on?").use_history)

    def test_facts_creative_and_chat(self):
        self.assertLess(chat_policy("Why do aeroplanes fly?").temperature,
                        chat_policy("Write a funny story").temperature)
        self.assertEqual(chat_policy("Hello").intent, "chat")
        self.assertTrue(followup("What about the A320?"))
