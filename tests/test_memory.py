import os
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from memory import ConversationMemory


class ConversationMemoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "data" / "memory.db"
        self.memory = ConversationMemory(self.path)
        self.memory.initialize()
        self.key = (100, 200)

    def test_persists_after_restart(self):
        self.memory.append(self.key, "Call me Alex", "Okay Alex")
        restarted = ConversationMemory(self.path)
        restarted.initialize()
        self.assertEqual(restarted.recent(self.key, 12), [
            {"role": "user", "content": "Call me Alex"},
            {"role": "assistant", "content": "Okay Alex"},
        ])

    def test_isolates_users_and_channels(self):
        self.memory.append(self.key, "mine", "reply")
        self.memory.append((100, 201), "another user", "reply")
        self.memory.append((101, 200), "another channel", "reply")
        self.assertEqual(self.memory.recent(self.key, 12)[0]["content"], "mine")
        self.assertEqual(self.memory.count(self.key), 1)
        self.assertEqual(self.memory.recent((999, 200), 12), [])

    def test_recent_history_is_bounded_and_ordered(self):
        for i in range(10):
            self.memory.append(self.key, str(i), f"reply {i}")
        self.assertEqual([m["content"] for m in self.memory.recent(self.key, 5)],
                         ["8", "reply 8", "9", "reply 9"])
        self.assertEqual(self.memory.recent(self.key, 0), [])
        self.assertEqual(self.memory.count(self.key), 10)

    def test_delete_only_own_scope_and_survives_restart(self):
        other_user = (100, 201)
        other_channel = (101, 200)
        for key in (self.key, other_user, other_channel):
            self.memory.append(key, "hello", "hi")
        self.assertEqual(self.memory.forget(self.key), 1)
        restarted = ConversationMemory(self.path)
        restarted.initialize()
        self.assertEqual(restarted.recent(self.key, 12), [])
        self.assertEqual(restarted.forget(self.key), 0)
        self.assertEqual(restarted.count(other_user), 1)
        self.assertEqual(restarted.count(other_channel), 1)
        restarted.append(self.key, "new", "reply")
        self.assertEqual(restarted.count(self.key), 1)

    def test_sql_like_text_is_preserved(self):
        text = "It's Dave'); DROP TABLE conversation_turns; -- 😀"
        self.memory.append(self.key, text, "reply")
        self.assertEqual(self.memory.recent(self.key, 2)[0]["content"], text)

    def test_relevant_retrieval_scoped_ranked_and_ordered(self):
        self.memory.append(self.key, "My favourite aircraft is the A321", "Nice!")
        self.memory.append(self.key, "I like coffee", "Good choice")
        self.memory.append(self.key, "My favourite aircraft livery is blue", "Lovely")
        self.memory.append((100, 201), "My favourite aircraft is secret", "Secret")
        self.memory.append((101, 200), "My favourite aircraft is private", "Private")
        self.assertEqual([m["content"] for m in self.memory.relevant(
            self.key, "What is my favourite aircraft?", 4)], [
                "My favourite aircraft is the A321", "Nice!",
                "My favourite aircraft livery is blue", "Lovely"])
        self.assertEqual(self.memory.relevant(self.key, "Hello", 4), [])
        self.assertEqual(self.memory.relevant(self.key, "favourite aircraft", 1), [])
        self.assertEqual(self.memory.relevant(self.key, "favourite aircraft", 4, 1)[0]["content"],
                         "My favourite aircraft livery is blue")
        self.memory.forget(self.key)
        self.assertEqual(self.memory.relevant(self.key, "favourite aircraft", 4), [])

    def test_followup_gets_latest_complete_exchange(self):
        self.memory.append(self.key, "I like planes", "Which one?")
        self.memory.append(self.key, "Airbus A321", "Nice!")
        self.assertEqual([m["content"] for m in self.memory.relevant(
            self.key, "Tell me more", 2)], ["Airbus A321", "Nice!"])

    def test_concurrent_writes(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda i: self.memory.append(self.key, str(i), "reply"), range(20)))
        self.assertEqual(self.memory.count(self.key), 20)

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_database_permissions(self):
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()

