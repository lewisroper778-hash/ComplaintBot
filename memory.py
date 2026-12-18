"""SQLite-backed conversation history, scoped by Discord channel and user."""
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from chat_policy import followup
from personality import valid_fact, FIELDS, extract_fact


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

            conn.execute("""
                CREATE TABLE IF NOT EXISTS personal_profiles (
                    channel_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    PRIMARY KEY (channel_id, user_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS personal_facts (
                    channel_id TEXT NOT NULL, user_id TEXT NOT NULL,
                    field TEXT NOT NULL, value TEXT NOT NULL,
                    PRIMARY KEY (channel_id, user_id, field)
                )
            """)

    def profile_enabled(self, key):
        with closing(self._connect()) as conn:
            return conn.execute(
                "SELECT 1 FROM personal_profiles WHERE channel_id=? AND user_id=?",
                tuple(map(str, key))).fetchone() is not None

    def set_profile(self, key, enabled):
        scope = tuple(map(str, key))
        with closing(self._connect()) as conn, conn:
            if enabled:
                conn.execute("INSERT OR IGNORE INTO personal_profiles VALUES (?, ?)", scope)
            else:
                conn.execute("DELETE FROM personal_facts WHERE channel_id=? AND user_id=?", scope)
                conn.execute("DELETE FROM personal_profiles WHERE channel_id=? AND user_id=?", scope)

    def facts(self, key):
        with closing(self._connect()) as conn:
            rows = conn.execute("""
                SELECT f.field, f.value FROM personal_facts f
                JOIN personal_profiles p USING (channel_id, user_id)
                WHERE f.channel_id=? AND f.user_id=? ORDER BY f.field
            """, tuple(map(str, key))).fetchall()
        return dict(rows)

    def remember(self, key, field, value):
        value = valid_fact(field, value)
        scope = tuple(map(str, key))
        with closing(self._connect()) as conn, conn:
            # One statement gates the write on consent; never recreate after opt-out.
            return bool(conn.execute("""
                INSERT INTO personal_facts (channel_id,user_id,field,value)
                SELECT ?,?,?,? WHERE EXISTS (
                    SELECT 1 FROM personal_profiles WHERE channel_id=? AND user_id=?
                )
                ON CONFLICT(channel_id,user_id,field) DO UPDATE SET value=excluded.value
            """, (*scope, field, value, *scope)).rowcount)

    def forget_fact(self, key, field):
        if field not in FIELDS:
            raise ValueError("Unknown profile field.")
        with closing(self._connect()) as conn, conn:
            return bool(conn.execute(
                "DELETE FROM personal_facts WHERE channel_id=? AND user_id=? AND field=?",
                (*map(str, key), field)).rowcount)

    def summary(self, key):
        """Bounded extractive recap of own recent user messages; no invented facts."""
        if not self.profile_enabled(key):
            return []
        exchanges = self.recent(key, 12)
        return [" ".join(m["content"].split())[:120] for m in exchanges
                if m["role"] == "user"][-4:]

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

    def relevant(self, key, query, max_messages, candidate_limit=200):
        """Rank bounded recent candidates by user-text overlap, then recency.

        Return complete pairs in chronological order; only follow-ups get an
        unmatched recent pair. No schema changes or cross-scope reads.
        """
        limit = max(0, max_messages // 2)
        if not limit:
            return []
        stop = set("the a an and or to of in on is are was were it that this for "
                   "what which who how why when where do does did you your my me "
                   "i we have has had can could would should tell please dave "
                   "about remember know say said".split())

        def words(text):
            return {word for word in re.findall(r"[\w]+", text.casefold())
                    if len(word) >= 3 and word not in stop}

        terms = words(query)
        with closing(self._connect()) as conn:
            rows = conn.execute("""
                SELECT id, user_message, assistant_message
                FROM conversation_turns
                WHERE channel_id = ? AND user_id = ?
                ORDER BY id DESC LIMIT ?
            """, (*map(str, key), min(500, max(1, candidate_limit)))).fetchall()
        ranked = sorted(
            ((len(terms & words(user)), row_id, user, reply)
             for row_id, user, reply in rows), reverse=True)
        chosen = [(row_id, user, reply) for score, row_id, user, reply in ranked
                  if score > 0][:limit]
        if rows and followup(query) and rows[0][0] not in {r[0] for r in chosen}:
            chosen = [rows[0], *chosen[:limit - 1]]
        return [{"role": role, "content": content}
                for _, user, reply in sorted(chosen)
                for role, content in (("user", user), ("assistant", reply))]

    def prompt_history(self, key, query, max_messages, *, factual=False, profile_enabled=False):
        """Separate unverified prior answers from user statements.

        Profile declarations are omitted when the structured profile is active:
        its latest value (or deletion) is authoritative. Raw history is retained
        until the user explicitly deletes it.
        """
        rows = self.relevant(key, query, max_messages)
        history, user_context = [], []
        for user, assistant in zip(rows[::2], rows[1::2]):
            if profile_enabled and extract_fact(user["content"]):
                continue
            if factual:
                user_context.append(user["content"][:400])
            else:
                history.extend((user, assistant))
        return history, user_context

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
            scope = tuple(map(str, key))
            conn.execute("DELETE FROM personal_facts WHERE channel_id=? AND user_id=?", scope)
            conn.execute("DELETE FROM personal_profiles WHERE channel_id=? AND user_id=?", scope)
            return conn.execute("""
                DELETE FROM conversation_turns
                WHERE channel_id = ? AND user_id = ?
            """, tuple(map(str, key))).rowcount
