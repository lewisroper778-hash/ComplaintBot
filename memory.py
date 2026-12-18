"""SQLite-backed conversation history, scoped by Discord channel and user."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path


class ConversationMemory:
    def __init__(self, path):
        self.path = Path(path)

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        try:
            conn.execute("PRAGMA secure_delete = ON")
            return conn
        except Exception:
            conn.close()
            raise

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Create new databases with owner-only permissions.
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with closing(self._connect()) as conn, conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS conversation_turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    channel_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    user_message TEXT NOT NULL,
                    assistant_message TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS conversation_scope
                ON conversation_turns (channel_id, user_id, id)
            """)

    def recent(self, key, max_messages):
        # Return complete exchanges in chronological order, never orphan replies.
        limit = max(0, max_messages // 2)
        if not limit:
            return []
        with closing(self._connect()) as conn:
            rows = conn.execute("""
                SELECT user_message, assistant_message
                FROM conversation_turns
                WHERE channel_id = ? AND user_id = ?
                ORDER BY id DESC LIMIT ?
            """, (*map(str, key), limit)).fetchall()
        return [
            {"role": role, "content": content}
            for user, assistant in reversed(rows)
            for role, content in (("user", user), ("assistant", assistant))
        ]

    def append(self, key, user_message, assistant_message):
        with closing(self._connect()) as conn, conn:
            conn.execute("""
                INSERT INTO conversation_turns
                    (channel_id, user_id, user_message, assistant_message)
                VALUES (?, ?, ?, ?)
            """, (*map(str, key), user_message, assistant_message))

    def count(self, key):
        with closing(self._connect()) as conn:
            return conn.execute("""
                SELECT COUNT(*) FROM conversation_turns
                WHERE channel_id = ? AND user_id = ?
            """, tuple(map(str, key))).fetchone()[0]

    def forget(self, key):
        with closing(self._connect()) as conn, conn:
            return conn.execute("""
                DELETE FROM conversation_turns
                WHERE channel_id = ? AND user_id = ?
            """, tuple(map(str, key))).rowcount
