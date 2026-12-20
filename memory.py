"""SQLite-backed conversation history, scoped by Discord channel and user."""
import os
import re
import sqlite3
import time
from companion import episode_text, reminder_text
from contextlib import closing
from pathlib import Path

from adaptive import safe_memory, similarity
from chat_policy import followup
from personality import valid_fact, FIELDS, extract_fact, context_mode, memory_request, retract_joke


def companion_declaration(text):
    return bool(re.match(r"^(?:dave[,!: ]+)?(?:remember (?:this )?event:|remind me in \d+ )", text.strip(), re.I))


class ConversationMemory:
    def __init__(self, path, *, automatic=False, auto_enroll=True):
        self.path = Path(path)
        self.automatic = automatic
        self.auto_enroll = auto_enroll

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

            conn.execute("""CREATE TABLE IF NOT EXISTS memory_choices (
                channel_id TEXT NOT NULL, user_id TEXT NOT NULL, enabled INTEGER NOT NULL,
                PRIMARY KEY(channel_id,user_id))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS banter_choices (
                channel_id TEXT NOT NULL,user_id TEXT NOT NULL,
                PRIMARY KEY(channel_id,user_id))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS quiz_totals (
                channel_id TEXT NOT NULL, user_id TEXT NOT NULL, label TEXT NOT NULL,
                points INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(channel_id,user_id))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS companion_episodes (
                channel_id TEXT NOT NULL, user_id TEXT NOT NULL, topic TEXT NOT NULL,
                detail TEXT NOT NULL, updated_at INTEGER NOT NULL,
                PRIMARY KEY(channel_id,user_id,topic))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS companion_reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id TEXT NOT NULL,
                user_id TEXT NOT NULL, detail TEXT NOT NULL, due_at INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending')""")
            conn.execute("CREATE INDEX IF NOT EXISTS reminder_due ON companion_reminders(status,due_at)")
            # An interrupted DM has unknown delivery state; don't resend it blindly.
            conn.execute("UPDATE companion_reminders SET status='failed' WHERE status='sending'")

    def save_episode(self, key, topic, detail):
        topic, detail = episode_text(topic, detail)
        if self.automatic and (not safe_memory(topic) or not safe_memory(detail)):
            raise ValueError("Save only a non-sensitive event.")
        scope = tuple(map(str, key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM personal_profiles WHERE channel_id=? AND user_id=?", scope).fetchone():
                return False
            existing = conn.execute("SELECT 1 FROM companion_episodes WHERE channel_id=? AND user_id=? AND topic=?", (*scope, topic.casefold())).fetchone()
            count = conn.execute("SELECT COUNT(*) FROM companion_episodes WHERE channel_id=? AND user_id=?", scope).fetchone()[0]
            if count >= 50 and not existing:
                raise ValueError("You have 50 saved events. Delete an old one first.")
            conn.execute("""INSERT INTO companion_episodes VALUES (?,?,?,?,?)
                ON CONFLICT(channel_id,user_id,topic) DO UPDATE SET detail=excluded.detail,updated_at=excluded.updated_at""",
                (*scope, topic.casefold(), detail, int(time.time())))
            return True

    def episodes(self, key):
        with closing(self._connect()) as conn:
            rows = conn.execute("""SELECT e.topic,e.detail,e.updated_at FROM companion_episodes e
                JOIN personal_profiles p USING(channel_id,user_id)
                WHERE e.channel_id=? AND e.user_id=? ORDER BY updated_at DESC, topic LIMIT 50""",
                tuple(map(str, key))).fetchall()
        return [row for row in rows if not self.automatic or (safe_memory(row[0]) and safe_memory(row[1]))]

    def relevant_episodes(self, key, query):
        terms = set(re.findall(r"\w{3,}", query.casefold())) - {"what","about","remember","that","have","with","from","your","please","tell"}
        rows = self.episodes(key)
        ranked = sorted(rows, key=lambda r: (len(terms & set(re.findall(r"\w{3,}", (r[0]+" "+r[1]).casefold()))),r[2]), reverse=True)
        return [{"topic": t, "detail": d} for t,d,_ in ranked
                if terms & set(re.findall(r"\w{3,}", (t+" "+d).casefold()))][:3]

    def forget_episode(self, key, topic):
        with closing(self._connect()) as conn, conn:
            return bool(conn.execute("DELETE FROM companion_episodes WHERE channel_id=? AND user_id=? AND topic=?",
                (*map(str,key), topic.strip().casefold())).rowcount)

    def last_seen(self, key):
        if self.automatic and self.opted_out(key):
            return None
        with closing(self._connect()) as conn:
            return conn.execute("SELECT MAX(strftime('%s',created_at)) FROM conversation_turns WHERE channel_id=? AND user_id=?",
                                tuple(map(str,key))).fetchone()[0]

    def add_reminder(self, key, detail, due_at):
        detail = reminder_text(detail)
        scope = tuple(map(str,key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT COUNT(*) FROM companion_reminders WHERE channel_id=? AND user_id=?",
                            scope).fetchone()[0] >= 20:
                raise ValueError("You have 20 reminders here. Cancel one first.")
            return conn.execute("INSERT INTO companion_reminders(channel_id,user_id,detail,due_at) VALUES(?,?,?,?)",
                (*scope,detail,int(due_at))).lastrowid

    def reminders(self, key):
        with closing(self._connect()) as conn:
            return conn.execute("SELECT id,detail,due_at,status FROM companion_reminders WHERE channel_id=? AND user_id=? ORDER BY due_at",
                                tuple(map(str,key))).fetchall()

    def cancel_reminder(self, key, reminder_id):
        with closing(self._connect()) as conn, conn:
            return bool(conn.execute("DELETE FROM companion_reminders WHERE channel_id=? AND user_id=? AND id=? AND status!='sending'",
                                     (*map(str,key),reminder_id)).rowcount)

    def due_reminders(self, now, limit=10):
        with closing(self._connect()) as conn:
            return conn.execute("SELECT id,channel_id,user_id FROM companion_reminders WHERE status='pending' AND due_at<=? ORDER BY due_at LIMIT ?",
                                (int(now),min(10,max(1,limit)))).fetchall()

    def claim_reminder(self, key, reminder_id):
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row=conn.execute("SELECT detail FROM companion_reminders WHERE channel_id=? AND user_id=? AND id=? AND status='pending'",
                             (*map(str,key),reminder_id)).fetchone()
            if row:
                conn.execute("UPDATE companion_reminders SET status='sending' WHERE id=?", (reminder_id,))
            return row[0] if row else None

    def finish_reminder(self, reminder_id, success):
        with closing(self._connect()) as conn, conn:
            if success:
                conn.execute("DELETE FROM companion_reminders WHERE id=? AND status='sending'", (reminder_id,))
            else:
                conn.execute("UPDATE companion_reminders SET status='failed' WHERE id=? AND status='sending'", (reminder_id,))


    def needs_notice(self, key):
        if not self.automatic or not self.auto_enroll:
            return False
        with closing(self._connect()) as conn:
            return not conn.execute("""SELECT 1 FROM memory_choices WHERE channel_id=? AND user_id=?
                UNION SELECT 1 FROM personal_profiles WHERE channel_id=? AND user_id=?""",
                (*map(str,key), *map(str,key))).fetchone()

    def enroll_after_notice(self, key):
        """Only called after an actual notice was delivered; never override opt-out."""
        scope=tuple(map(str,key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("INSERT OR IGNORE INTO memory_choices VALUES (?,?,1)",scope).rowcount:
                return False
            conn.execute("INSERT OR IGNORE INTO personal_profiles VALUES (?,?)",scope)
            return True

    def opted_out(self,key):
        with closing(self._connect()) as conn:
            return bool(conn.execute("SELECT 1 FROM memory_choices WHERE channel_id=? AND user_id=? AND enabled=0",
                                     tuple(map(str,key))).fetchone())

    def spontaneous_enabled(self,key):
        with closing(self._connect()) as conn:
            return bool(conn.execute("SELECT 1 FROM banter_choices WHERE channel_id=? AND user_id=?",
                                     tuple(map(str,key))).fetchone())

    def set_spontaneous(self,key,enabled):
        with closing(self._connect()) as conn, conn:
            if enabled:
                conn.execute("INSERT OR IGNORE INTO banter_choices VALUES (?,?)",tuple(map(str,key)))
            else:
                conn.execute("DELETE FROM banter_choices WHERE channel_id=? AND user_id=?",tuple(map(str,key)))

    def quiz_point(self,key,label):
        if self.opted_out(key) or (self.automatic and not self.profile_enabled(key)):
            return
        with closing(self._connect()) as conn, conn:
            conn.execute("""INSERT INTO quiz_totals VALUES(?,?,?,1)
                ON CONFLICT(channel_id,user_id) DO UPDATE SET label=excluded.label,points=points+1""",
                (*map(str,key),label[:60]))

    def quiz_leaderboard(self,channel):
        with closing(self._connect()) as conn:
            return conn.execute("SELECT label,points FROM quiz_totals WHERE channel_id=? ORDER BY points DESC,label LIMIT 10",
                                (str(channel),)).fetchall()

    def semantic_topics(self,key,query,limit=3):
        """CPU-bounded concept matching over own non-sensitive messages only."""
        if not self.profile_enabled(key) or not safe_memory(query):
            return []
        with closing(self._connect()) as conn:
            rows=conn.execute("""SELECT user_message FROM conversation_turns WHERE channel_id=? AND user_id=?
                ORDER BY id DESC LIMIT 2000""",tuple(map(str,key))).fetchall()
        candidates=[]
        seen=set()
        for i,(message,) in enumerate(rows):
            if (not safe_memory(message) or message.casefold() in seen or extract_fact(message)
                or memory_request(message) or companion_declaration(message) or retract_joke(message)
                or context_mode(message)!="ordinary" or (i and retract_joke(rows[i-1][0]))):
                continue
            score=similarity(query,message)
            if score>=.24:
                seen.add(message.casefold())
                candidates.append((score,-i," ".join(message.split())[:160]))
        return [m for _,_,m in sorted(candidates,reverse=True)[:min(5,max(0,limit))]]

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
                conn.execute("INSERT OR REPLACE INTO memory_choices VALUES (?,?,1)", scope)
            else:
                conn.execute("INSERT OR REPLACE INTO memory_choices VALUES (?,?,0)", scope)
                conn.execute("DELETE FROM quiz_totals WHERE channel_id=? AND user_id=?",scope)
                conn.execute("DELETE FROM banter_choices WHERE channel_id=? AND user_id=?",scope)
                conn.execute("DELETE FROM companion_episodes WHERE channel_id=? AND user_id=?", scope)
                conn.execute("DELETE FROM personal_facts WHERE channel_id=? AND user_id=?", scope)
                conn.execute("DELETE FROM personal_profiles WHERE channel_id=? AND user_id=?", scope)

    def facts(self, key):
        with closing(self._connect()) as conn:
            rows = conn.execute("""
                SELECT f.field, f.value FROM personal_facts f
                JOIN personal_profiles p USING (channel_id, user_id)
                WHERE f.channel_id=? AND f.user_id=? ORDER BY f.field
            """, tuple(map(str, key))).fetchall()
        return {field:value for field,value in rows if not self.automatic or safe_memory(value)}

    def remember(self, key, field, value):
        value = valid_fact(field, value)
        if self.automatic and not safe_memory(value):
            raise ValueError("Only ordinary non-sensitive preferences can be saved.")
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

    def summary(self, key, query=None):
        """Bounded extractive recap of own recent user messages; no invented facts."""
        if not self.profile_enabled(key):
            return []
        exchanges = self.recent(key, 12) if query is None else self.relevant(key, query, 8)
        return [" ".join(m["content"].split())[:120] for m in exchanges
                if m["role"] == "user" and (not self.automatic or safe_memory(m["content"])) and not companion_declaration(m["content"])
                and not memory_request(m["content"]) and context_mode(m["content"]) == "ordinary"][-4:]

    def recent(self, key, max_messages):
        # Return complete exchanges in chronological order, never orphan replies.
        limit = max(0, max_messages // 2)
        if not limit or (self.automatic and self.opted_out(key)):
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
            if not self.automatic or (safe_memory(user) and safe_memory(assistant))
            for role, content in (("user", user), ("assistant", assistant))
        ]

    def relevant(self, key, query, max_messages, candidate_limit=200):
        """Rank bounded recent candidates by user-text overlap, then recency.

        Return complete pairs in chronological order; only follow-ups get an
        unmatched recent pair. No schema changes or cross-scope reads.
        """
        limit = max(0, max_messages // 2)
        if not limit or (self.automatic and self.opted_out(key)):
            return []
        stop = set("the a an and or to of in on is are was were it that this for "
                   "what which who how why when where do does did you your my me "
                   "i we have has had can could would should tell please dave "
                   "about remember know say said".split())

        def words(text):
            def stem(word):
                if len(word) > 4 and word.endswith("ies"):
                    return word[:-3] + "y"
                if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
                    return word[:-1]
                return word
            return {stem(word) for word in re.findall(r"[\w]+", text.casefold())
                    if len(word) >= 3 and word not in stop}

        terms = words(query)
        with closing(self._connect()) as conn:
            rows = conn.execute("""
                SELECT id, user_message, assistant_message
                FROM conversation_turns
                WHERE channel_id = ? AND user_id = ?
                ORDER BY id DESC LIMIT ?
            """, (*map(str, key), min(500, max(1, candidate_limit)))).fetchall()
        # A direct "I was joking" retracts the immediately preceding turn.
        # Keep raw history for /memory and /forget, not as factual prompt context.
        retracted_ids = {rows[i+1][0] for i, row in enumerate(rows[:-1])
                         if retract_joke(row[1])}
        rows = [row for row in rows if row[0] not in retracted_ids]
        ranked = sorted(
            ((len(terms & words(user)), row_id, user, reply)
             for row_id, user, reply in rows), reverse=True)
        chosen = [(row_id, user, reply) for score, row_id, user, reply in ranked
                  if score > 0][:limit]
        if rows and followup(query):
            # The most recent exchange wins pronoun/revision resolution, even
            # if older messages share more words. Other matches are optional.
            chosen = [rows[0], *[row for row in chosen if row[0] != rows[0][0]][:limit - 1]]
        return [{"role": role, "content": content}
                for _, user, reply in sorted(chosen)
                for role, content in (("user", user), ("assistant", reply))]

    def recall(self, key, topic):
        """Explicit private retrieval across older history; never a verified fact.
        Scan at most 5000 own turns and return at most five literal excerpts.
        """
        topic = " ".join(topic.split()).casefold()[:100]
        if len(topic) < 3:
            return []
        with closing(self._connect()) as conn:
            rows = conn.execute("""SELECT t.user_message FROM conversation_turns t
                JOIN personal_profiles p USING(channel_id,user_id)
                WHERE t.channel_id=? AND t.user_id=?
                ORDER BY t.id DESC LIMIT 5000""", tuple(map(str,key))).fetchall()
        excerpts = []
        for i, (message,) in enumerate(rows):
            if i and retract_joke(rows[i-1][0]):
                continue
            if ((self.automatic and not safe_memory(message)) or topic not in message.casefold() or extract_fact(message) or memory_request(message)
                    or companion_declaration(message) or retract_joke(message)
                    or context_mode(message) != "ordinary"):
                continue
            excerpts.append(" ".join(message.split())[:240])
            if len(excerpts) == 5:
                break
        return excerpts or self.semantic_topics(key, topic, 5)

    def prompt_history(self, key, query, max_messages, *, factual=False, profile_enabled=False):
        """Separate unverified prior answers from user statements.

        Name declarations are always omitted; other profile declarations are omitted when the structured profile is active:
        its latest value (or deletion) is authoritative. Raw history is retained
        until the user explicitly deletes it.
        """
        rows = self.relevant(key, query, max_messages, candidate_limit=500 if profile_enabled else 200)
        history, user_context = [], []
        for user, assistant in zip(rows[::2], rows[1::2]):
            fact = extract_fact(user["content"])
            if self.automatic and (not safe_memory(user["content"]) or not safe_memory(assistant["content"])):
                continue
            if (companion_declaration(user["content"]) or memory_request(user["content"])
                    or retract_joke(user["content"]) or (fact and (profile_enabled or fact[0] == "name"))):
                continue
            if not followup(query) and context_mode(query) == "ordinary" and context_mode(user["content"]) != "ordinary":
                continue
            if factual:
                user_context.append(user["content"][:400])
            else:
                history.extend((user, assistant))
        return history, user_context

    def append(self, key, user_message, assistant_message):
        if self.automatic and (not self.profile_enabled(key) or self.opted_out(key)
                               or not safe_memory(user_message) or not safe_memory(assistant_message)):
            return
        with closing(self._connect()) as conn, conn:
            if self.automatic:
                conn.execute("BEGIN IMMEDIATE")
                if conn.execute("SELECT 1 FROM memory_choices WHERE channel_id=? AND user_id=? AND enabled=0",tuple(map(str,key))).fetchone():
                    return
                last=conn.execute("""SELECT user_message,assistant_message FROM conversation_turns
                    WHERE channel_id=? AND user_id=? ORDER BY id DESC LIMIT 1""",tuple(map(str,key))).fetchone()
                if last==(user_message,assistant_message):
                    return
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
            if self.automatic:
                conn.execute("INSERT OR REPLACE INTO memory_choices VALUES (?,?,0)",scope)
            conn.execute("DELETE FROM quiz_totals WHERE channel_id=? AND user_id=?",scope)
            conn.execute("DELETE FROM banter_choices WHERE channel_id=? AND user_id=?",scope)
            conn.execute("DELETE FROM companion_episodes WHERE channel_id=? AND user_id=?", scope)
            conn.execute("DELETE FROM companion_reminders WHERE channel_id=? AND user_id=?", scope)
            conn.execute("DELETE FROM personal_facts WHERE channel_id=? AND user_id=?", scope)
            conn.execute("DELETE FROM personal_profiles WHERE channel_id=? AND user_id=?", scope)
            return conn.execute("""
                DELETE FROM conversation_turns
                WHERE channel_id = ? AND user_id = ?
            """, tuple(map(str, key))).rowcount
