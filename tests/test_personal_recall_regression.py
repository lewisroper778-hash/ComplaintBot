import unittest
from personality import memory_request


class PersonalRecallRegression(unittest.TestCase):
    def test_name_variants(self):
        for question in ("What's my name?", "whats my name", "Who am I?",
                         "Do you know my name?", "Do you remember my nickname?",
                         "Can you tell me my name?", "What did I tell you my name was?"):
            with self.subTest(question=question):
                self.assertEqual(memory_request(question), ("recall", "name"))

    def test_other_preferences(self):
        self.assertEqual(memory_request("What's my favourite colour?"),
                         ("recall", "favourite_colour"))

    def test_no_other_person_lookup(self):
        for question in ("What's your name?", "What's Tom's name?",
                         "Who is my husband?", "Remember my name is Tom"):
            with self.subTest(question=question):
                self.assertIsNone(memory_request(question))

    def test_delete_unchanged(self):
        self.assertEqual(memory_request("Forget my name"), ("delete", "name"))


if __name__ == "__main__":
    unittest.main()
