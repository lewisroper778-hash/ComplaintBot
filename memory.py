"""SQLite-backed conversation history, scoped by Discord channel and user."""
import os
import re
import sqlite3
import time
from companion import episode_text, reminder_text
from contextlib import closing
from pathlib import Path

from adaptive import safe_memory, safe_turn, similarity, PRIVATE
from conversation import FILLERS
from natural_learning import research_cache_key, sourced_receipt
from learning import Entry, MAX_NOTES, MAX_IMPORT_BATCH, parse_line, safe_value, explicit_save
from chat_policy import followup
from semantic_memory import CUSTOM_PREFIX, MAX_CUSTOM_FIELDS, valid_label, parse_custom, fallback_source
from personality import REMEMBER_PREFIX
from learning import clean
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
            conn.execute("""CREATE TABLE IF NOT EXISTS memory_recovery_exclusions (
                channel_id TEXT NOT NULL, user_id TEXT NOT NULL, field TEXT NOT NULL,
                PRIMARY KEY(channel_id,user_id,field))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS speech_choices (channel_id TEXT NOT NULL, user_id TEXT NOT NULL, phrase TEXT NOT NULL, PRIMARY KEY(channel_id,user_id,phrase))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS morning_subscriptions (
                user_id TEXT PRIMARY KEY, channel_id TEXT NOT NULL)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS morning_deliveries (
                user_id TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY(user_id,day))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS public_morning_deliveries (
                channel_id TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY(channel_id,day))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS christmas_deliveries (
                channel_id TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY(channel_id,day))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS learning_feedback (
                turn_id INTEGER PRIMARY KEY, channel_id TEXT NOT NULL, user_id TEXT NOT NULL,
                rating TEXT NOT NULL CHECK(rating IN ('positive','negative')))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS research_receipts (channel_id TEXT NOT NULL,user_id TEXT NOT NULL,query TEXT NOT NULL,answer TEXT NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(channel_id,user_id,query))""")
            conn.execute("CREATE INDEX IF NOT EXISTS feedback_scope ON learning_feedback(channel_id,user_id,turn_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS reminder_due ON companion_reminders(status,due_at)")
            # An interrupted DM has unknown delivery state; don't resend it blindly.
            conn.execute("UPDATE companion_reminders SET status='failed' WHERE status='sending'")

    def cache_research(self,key,query,answer,now=None):
        normalized=research_cache_key(query)
        if not normalized or not sourced_receipt(answer):
            return False
        scope=tuple(map(str,key)); now=int(time.time() if now is None else now)
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self._consented(conn,scope):
                return False
            conn.execute("DELETE FROM research_receipts WHERE created<?",(now-3600,))
            conn.execute("INSERT OR REPLACE INTO research_receipts VALUES (?,?,?,?,?)",(*scope,normalized,answer,now))
            conn.execute("""DELETE FROM research_receipts WHERE channel_id=? AND user_id=? AND query NOT IN
                (SELECT query FROM research_receipts WHERE channel_id=? AND user_id=? ORDER BY created DESC,query LIMIT 20)""",(*scope,*scope))
            return True

    def cached_research(self,key,query,now=None):
        normalized=research_cache_key(query)
        if not normalized:
            return None
        now=int(time.time() if now is None else now)
        with closing(self._connect()) as conn:
            scope=tuple(map(str,key))
            if not self._consented(conn,scope):
                return None
            row=conn.execute("SELECT answer FROM research_receipts WHERE channel_id=? AND user_id=? AND query=? AND created BETWEEN ? AND ?",(*scope,normalized,now-3600,now)).fetchone()
            return row[0] if row and sourced_receipt(row[0]) else None

    def optimize(self):
        with closing(self._connect()) as conn, conn:
            conn.execute("PRAGMA optimize")

    def set_morning(self, key, enabled):
        scope = tuple(map(str,key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if enabled:
                if not self._consented(conn, scope):
                    return False
                conn.execute("INSERT OR REPLACE INTO morning_subscriptions(user_id,channel_id) VALUES (?,?)",(scope[1],scope[0]))
            else:
                conn.execute("DELETE FROM morning_subscriptions WHERE user_id=?",(scope[1],))
            return True

    def morning_candidates(self, day, limit=10):
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM morning_deliveries WHERE day < date(?, '-7 days')",(day,))
            return conn.execute("""SELECT s.channel_id,s.user_id FROM morning_subscriptions s
                JOIN personal_profiles p USING(channel_id,user_id)
                WHERE NOT EXISTS (SELECT 1 FROM morning_deliveries d WHERE d.user_id=s.user_id AND d.day=?)
                AND NOT EXISTS (SELECT 1 FROM memory_choices c WHERE c.channel_id=s.channel_id AND c.user_id=s.user_id AND c.enabled=0)
                ORDER BY s.user_id LIMIT ?""",(day,limit)).fetchall()

    def claim_public_morning(self, channel_id, day):
        with closing(self._connect()) as conn, conn:
            return bool(conn.execute("INSERT OR IGNORE INTO public_morning_deliveries VALUES (?,?)",
                                     (str(channel_id),day)).rowcount)

    def claim_christmas(self,channel_id,day):
        """Persist the claim before sending so a restart cannot double-ping everyone."""
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            return bool(conn.execute("INSERT OR IGNORE INTO christmas_deliveries VALUES (?,?)",
                                     (str(channel_id),day)).rowcount)

    def claim_morning(self, key, day):
        scope=tuple(map(str,key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self._consented(conn,scope) or not conn.execute(
                "SELECT 1 FROM morning_subscriptions WHERE channel_id=? AND user_id=?",scope).fetchone():
                return False
            return bool(conn.execute("INSERT OR IGNORE INTO morning_deliveries VALUES (?,?)",(scope[1],day)).rowcount)

    def rate_last(self, key, rating):
        if rating not in ("positive","negative"):
            return False
        scope=tuple(map(str,key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self._consented(conn,scope):
                return False
            row=conn.execute("""SELECT id,CAST(strftime('%s',created_at) AS INTEGER) FROM conversation_turns
                WHERE channel_id=? AND user_id=? ORDER BY id DESC LIMIT 1""",scope).fetchone()
            if row and row[1] is not None and 0<=int(time.time())-row[1]<=1800:
                conn.execute("INSERT OR REPLACE INTO learning_feedback VALUES (?,?,?,?)",(row[0],*scope,rating))
                return True
            return False

    def reply_exchange(self, key, text):
        """Recover a previously delivered own answer after a Discord cache miss/restart."""
        if not safe_turn(text):
            return None
        rows = self.recent(key, 40)
        for question, answer in reversed(list(zip(rows[::2], rows[1::2]))):
            saved = answer["content"]
            if text == saved or (len(text) >= 120 and text in saved):
                return question["content"], saved
        return None

    def retry_target(self,key, now=None):
        """Only the latest recent, own, ordinary substantive question is eligible."""
        scope=tuple(map(str,key)); now=int(time.time() if now is None else now)
        from chat_policy import chat_policy, followup
        from conversation_upgrade import retry_request
        with closing(self._connect()) as conn:
            if not self._consented(conn,scope):
                return None
            row=conn.execute("""SELECT user_message,assistant_message,CAST(strftime('%s',created_at) AS INTEGER)
                FROM conversation_turns WHERE channel_id=? AND user_id=? ORDER BY id DESC LIMIT 1""",scope).fetchone()
        if not row or row[2] is None or not 0 <= now-row[2] <= 1800:
            return None
        question,answer,_=row
        if (not safe_turn(question) or not safe_turn(answer) or extract_fact(question)
            or explicit_save(question) or memory_request(question) or companion_declaration(question)
            or retry_request(question) or followup(question) or context_mode(question)!="ordinary"
            or "[excerpt]" in question or chat_policy(question).intent not in {"factual","math","technical","reasoning"}):
            return None
        return question,answer

    def day_recall(self,key,start,end):
        scope=tuple(map(str,key))
        with closing(self._connect()) as conn:
            if not self._consented(conn,scope):
                return []
            rows=conn.execute("""SELECT user_message,created_at FROM conversation_turns
                WHERE channel_id=? AND user_id=? AND created_at>=? AND created_at<?
                ORDER BY id DESC LIMIT 100""",(*scope,start,end)).fetchall()
        # Only what this user wrote, and skip preference declarations and jokes.
        output=[]
        for i,(message,_) in enumerate(rows):
            if i and retract_joke(rows[i-1][0]):
                continue
            if (not safe_memory(message) or extract_fact(message) or explicit_save(message)
                or memory_request(message) or companion_declaration(message)
                or retract_joke(message) or context_mode(message)!="ordinary"):
                continue
            excerpt=" ".join(message.split())[:220]
            if excerpt not in output:
                output.append(excerpt)
            if len(output)==5:
                break
        return output

    def learning_examples(self, key, query):
        if not self.profile_enabled(key) or not safe_memory(query):
            return []
        with closing(self._connect()) as conn:
            rows=conn.execute("""SELECT t.user_message,t.assistant_message,f.rating FROM learning_feedback f
                JOIN conversation_turns t ON t.id=f.turn_id AND t.channel_id=f.channel_id AND t.user_id=f.user_id
                WHERE f.channel_id=? AND f.user_id=? AND NOT EXISTS (SELECT 1 FROM memory_choices c WHERE c.channel_id=f.channel_id AND c.user_id=f.user_id AND c.enabled=0) ORDER BY f.turn_id DESC LIMIT 100""",tuple(map(str,key))).fetchall()
        return [{"question":q[:160],"answer_unverified":a[:220] if r=="positive" else "", "feedback":r} for q,a,r in rows
                if safe_memory(q) and safe_memory(a) and similarity(q,query)>=.35
                and not extract_fact(q) and not memory_request(q) and not explicit_save(q)
                and not companion_declaration(q) and context_mode(q)=="ordinary"][:2]

    def forget_last(self, key):
        scope=tuple(map(str,key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row=conn.execute("SELECT id,user_message FROM conversation_turns WHERE channel_id=? AND user_id=? ORDER BY id DESC LIMIT 1",scope).fetchone()
            if not row:
                return False
            entry = parse_line(row[1])
            fact=extract_fact(row[1]) or ((entry.field, entry.value) if entry and not entry.note else None)
            if fact:
                conn.execute("DELETE FROM personal_facts WHERE channel_id=? AND user_id=? AND field=? AND value=?",(*scope,*fact))
                conn.execute("INSERT OR IGNORE INTO memory_recovery_exclusions VALUES (?,?,?)",(*scope,fact[0]))
            if not fact and explicit_save(row[1]):
                source = fallback_source(REMEMBER_PREFIX.sub("",clean(row[1]),count=1))
                if source:
                    candidates = conn.execute("SELECT field FROM personal_facts WHERE channel_id=? AND user_id=? AND field LIKE 'custom:%' AND value=?",(*scope,source)).fetchall()
                    for (field,) in candidates:
                        conn.execute("DELETE FROM personal_facts WHERE channel_id=? AND user_id=? AND field=? AND value=?",(*scope,field,source))
                        conn.execute("INSERT OR IGNORE INTO memory_recovery_exclusions VALUES (?,?,?)",(*scope,field))
            conn.execute("DELETE FROM learning_feedback WHERE turn_id=?",(row[0],))
            conn.execute("DELETE FROM conversation_turns WHERE id=?",(row[0],))
            return True

    def save_episode(self, key, topic, detail):
        topic, detail = episode_text(topic, detail)
        if self.automatic and (not safe_memory(topic) or not safe_memory(detail)):
            raise ValueError("Save only a non-sensitive event.")
        scope = tuple(map(str, key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self._consented(conn, scope):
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
                WHERE e.channel_id=? AND e.user_id=? AND NOT EXISTS (
                    SELECT 1 FROM memory_choices c WHERE c.channel_id=e.channel_id
                    AND c.user_id=e.user_id AND c.enabled=0) ORDER BY updated_at DESC, topic LIMIT 50""",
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
        """Legacy enrolment primitive; never override opt-out."""
        scope=tuple(map(str,key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("INSERT OR IGNORE INTO memory_choices VALUES (?,?,1)",scope).rowcount:
                return False
            conn.execute("INSERT OR IGNORE INTO personal_profiles VALUES (?,?)",scope)
            return True

    def enroll_under_terms(self,key):
        """The administrator has disclosed memory in server terms; no chat notice."""
        return bool(self.automatic and self.auto_enroll and self.needs_notice(key) and self.enroll_after_notice(key))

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
                or memory_request(message) or explicit_save(message) or companion_declaration(message) or retract_joke(message)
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
                "SELECT 1 FROM personal_profiles p WHERE channel_id=? AND user_id=? AND NOT EXISTS "
                "(SELECT 1 FROM memory_choices c WHERE c.channel_id=p.channel_id AND c.user_id=p.user_id AND c.enabled=0)",
                tuple(map(str, key))).fetchone() is not None

    def set_profile(self, key, enabled):
        scope = tuple(map(str, key))
        with closing(self._connect()) as conn, conn:
            if enabled:
                conn.execute("INSERT OR IGNORE INTO personal_profiles VALUES (?, ?)", scope)
                conn.execute("INSERT OR REPLACE INTO memory_choices VALUES (?,?,1)", scope)
            else:
                conn.execute("INSERT OR REPLACE INTO memory_choices VALUES (?,?,0)", scope)
                conn.execute("INSERT OR IGNORE INTO memory_recovery_exclusions VALUES (?,?,'*')", scope)
                conn.execute("DELETE FROM quiz_totals WHERE channel_id=? AND user_id=?",scope)
                conn.execute("DELETE FROM banter_choices WHERE channel_id=? AND user_id=?",scope)
                conn.execute("DELETE FROM speech_choices WHERE channel_id=? AND user_id=?",scope)
                conn.execute("DELETE FROM morning_subscriptions WHERE channel_id=? AND user_id=?",scope)
                conn.execute("DELETE FROM learning_feedback WHERE channel_id=? AND user_id=?",scope)
                conn.execute("DELETE FROM research_receipts WHERE channel_id=? AND user_id=?",scope)
                conn.execute("DELETE FROM companion_episodes WHERE channel_id=? AND user_id=?", scope)
                conn.execute("DELETE FROM personal_facts WHERE channel_id=? AND user_id=?", scope)
                conn.execute("DELETE FROM personal_profiles WHERE channel_id=? AND user_id=?", scope)

    def speech_choices(self, key):
        scope = tuple(map(str,key))
        with closing(self._connect()) as conn:
            if not self._consented(conn,scope):
                return ()
            return tuple(r[0] for r in conn.execute("SELECT phrase FROM speech_choices WHERE channel_id=? AND user_id=? ORDER BY phrase",scope) if r[0] in FILLERS)

    def set_speech_choice(self, key, phrase, blocked):
        if phrase not in FILLERS:
            raise ValueError("Unknown filler phrase.")
        scope = tuple(map(str,key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self._consented(conn,scope):
                return False
            if blocked:
                conn.execute("INSERT OR IGNORE INTO speech_choices VALUES (?,?,?)",(*scope,phrase))
            else:
                conn.execute("DELETE FROM speech_choices WHERE channel_id=? AND user_id=? AND phrase=?",(*scope,phrase))
            return True

    def facts(self, key):
        with closing(self._connect()) as conn:
            rows = conn.execute("""
                SELECT f.field, f.value FROM personal_facts f
                JOIN personal_profiles p USING (channel_id, user_id)
                WHERE f.channel_id=? AND f.user_id=?
                AND NOT EXISTS (SELECT 1 FROM memory_choices c WHERE c.channel_id=f.channel_id
                    AND c.user_id=f.user_id AND c.enabled=0) ORDER BY f.field
            """, tuple(map(str, key))).fetchall()
        return {field:value for field,value in rows if not self.automatic or safe_memory(value)}

    def remember(self, key, field, value):
        value = valid_fact(field, value)
        if self.automatic and not safe_memory(value):
            raise ValueError("Only ordinary non-sensitive preferences can be saved.")
        scope = tuple(map(str, key))
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self._consented(conn, scope):
                return False
            if field.startswith(CUSTOM_PREFIX) and not conn.execute("SELECT 1 FROM personal_facts WHERE channel_id=? AND user_id=? AND field=?", (*scope,field)).fetchone():
                if conn.execute("SELECT COUNT(*) FROM personal_facts WHERE channel_id=? AND user_id=? AND field LIKE 'custom:%'",scope).fetchone()[0] >= MAX_CUSTOM_FIELDS:
                    raise ValueError("Custom memory limit reached. Delete an old memory first.")
            conn.execute("""INSERT INTO personal_facts VALUES (?,?,?,?)
                ON CONFLICT(channel_id,user_id,field) DO UPDATE SET value=excluded.value""",
                (*scope, field, value))
            return conn.execute("""SELECT value FROM personal_facts
                WHERE channel_id=? AND user_id=? AND field=?""", (*scope, field)).fetchone() == (value,)

    @staticmethod
    def _consented(conn, scope):
        return bool(conn.execute("""SELECT 1 FROM personal_profiles p
            WHERE channel_id=? AND user_id=? AND NOT EXISTS (
                SELECT 1 FROM memory_choices c WHERE c.channel_id=p.channel_id
                AND c.user_id=p.user_id AND c.enabled=0)""", scope).fetchone())

    def learn(self, key, entries, *, replace=False, recovery=False):
        """Validate and write small batches in one transaction; report committed facts only."""
        if len(entries) > 250:
            raise ValueError("Too many entries.")
        scope = tuple(map(str,key))
        # Last distinct value in an explicit file wins; duplicate rows collapse.
        unique = {}
        saved, unchanged, conflicts = [], 0, 0
        for e in entries:
            k = (e.note,e.field)
            previous = unique.get(k)
            if previous:
                if previous.value.casefold() == e.value.casefold():
                    unchanged += 1
                else:
                    conflicts += 1
            unique[k] = e
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self._consented(conn, scope):
                raise ValueError("Enable /profile first. Nothing was saved.")
            excluded = {r[0] for r in conn.execute(
                "SELECT field FROM memory_recovery_exclusions WHERE channel_id=? AND user_id=?", scope)}
            rows = list(unique.values())
            for start in range(0,len(rows),MAX_IMPORT_BATCH):
                for e in rows[start:start+MAX_IMPORT_BATCH]:
                    value = valid_fact("interests" if e.note else e.field,e.value)
                    field = valid_fact("interests",e.field).casefold() if e.note else e.field
                    if not safe_value(field) or not safe_value(value):
                        raise ValueError("An entry failed the privacy filter. Nothing was saved.")
                    if recovery and (e.note or "*" in excluded or field in excluded):
                        conflicts += 1
                        continue
                    table, column, valcol = ("companion_episodes","topic","detail") if e.note else ("personal_facts","field","value")
                    existing = conn.execute(f"SELECT {valcol} FROM {table} WHERE channel_id=? AND user_id=? AND {column}=?",(*scope,field)).fetchone()
                    if existing and existing[0].casefold() == value.casefold():
                        unchanged += 1
                        continue
                    if existing and not replace:
                        conflicts += 1
                        continue
                    if e.note:
                        count = conn.execute("SELECT COUNT(*) FROM companion_episodes WHERE channel_id=? AND user_id=?",scope).fetchone()[0]
                        if not existing and count >= MAX_NOTES:
                            conflicts += 1
                            continue
                        conn.execute("""INSERT INTO companion_episodes VALUES (?,?,?,?,?)
                            ON CONFLICT(channel_id,user_id,topic) DO UPDATE SET detail=excluded.detail,updated_at=excluded.updated_at""",
                            (*scope,field,value,int(time.time())))
                    else:
                        if field.startswith(CUSTOM_PREFIX) and not existing and conn.execute("SELECT COUNT(*) FROM personal_facts WHERE channel_id=? AND user_id=? AND field LIKE 'custom:%'",scope).fetchone()[0] >= MAX_CUSTOM_FIELDS:
                            conflicts += 1
                            continue
                        conn.execute("""INSERT INTO personal_facts VALUES (?,?,?,?)
                            ON CONFLICT(channel_id,user_id,field) DO UPDATE SET value=excluded.value""",(*scope,field,value))
                    if conn.execute(f"SELECT {valcol} FROM {table} WHERE channel_id=? AND user_id=? AND {column}=?",(*scope,field)).fetchone() != (value,):
                        raise RuntimeError("Memory write could not be verified.")
                    saved.append(Entry(field,value,e.note))
        return saved, unchanged, conflicts

    def recovery_candidates(self, key):
        """Only recover supported user declarations; don't resurrect known deletes."""
        scope = tuple(map(str,key))
        with closing(self._connect()) as conn:
            if not self._consented(conn,scope):
                return []
            excluded = {r[0] for r in conn.execute(
                "SELECT field FROM memory_recovery_exclusions WHERE channel_id=? AND user_id=?",scope)}
            if "*" in excluded:
                return []
            rows = conn.execute("""SELECT user_message FROM conversation_turns
                WHERE channel_id=? AND user_id=? ORDER BY id DESC LIMIT 2000""",scope).fetchall()
        facts = self.facts(key)
        recovered, blocked = {}, set(excluded)|set(facts)
        for i,(text,) in enumerate(rows):
            request = memory_request(text)
            if request and request[0] == "delete":
                blocked.add(request[1])
                continue
            entry = parse_line(text)
            if not entry or entry.note or entry.field in blocked or entry.field in recovered:
                continue
            if i and retract_joke(rows[i-1][0]):
                blocked.add(entry.field)
                continue
            recovered[entry.field] = entry
        return list(recovered.values())

    def forget_fact(self, key, field):
        if field not in FIELDS and not (field.startswith(CUSTOM_PREFIX) and valid_label(field[len(CUSTOM_PREFIX):])):
            raise ValueError("Unknown profile field.")
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT OR IGNORE INTO memory_recovery_exclusions VALUES (?,?,?)", (*map(str,key),field))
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
                and not memory_request(m["content"]) and not explicit_save(m["content"]) and context_mode(m["content"]) == "ordinary"][-4:]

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
            if not self.automatic or (safe_turn(user) and safe_turn(assistant))
            for role, content in (("user", user), ("assistant", assistant))
        ]

    def relevant(self, key, query, max_messages, candidate_limit=200, *, include_recent=False):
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
                SELECT t.id, t.user_message, t.assistant_message, f.rating
                FROM conversation_turns t LEFT JOIN learning_feedback f ON f.turn_id=t.id AND f.channel_id=t.channel_id AND f.user_id=t.user_id
                WHERE t.channel_id = ? AND t.user_id = ?
                ORDER BY t.id DESC LIMIT ?
            """, (*map(str, key), min(500, max(1, candidate_limit)))).fetchall()
        # A direct "I was joking" retracts the immediately preceding turn.
        # Keep raw history for /memory and /forget, not as factual prompt context.
        retracted_ids = {rows[i+1][0] for i, row in enumerate(rows[:-1])
                         if retract_joke(row[1])}
        rows = [row[:3] for row in rows if row[0] not in retracted_ids and
                (row[3]!="negative" or (row is rows[0] and followup(query)))]
        ranked = sorted(
            ((len(terms & words(user)), row_id, user, reply)
             for row_id, user, reply in rows), reverse=True)
        chosen = [(row_id, user, reply) for score, row_id, user, reply in ranked
                  if score > 0][:limit]
        if rows and followup(query):
            # The most recent exchange wins pronoun/revision resolution, even
            # if older messages share more words. Other matches are optional.
            chosen = rows[:limit]
        elif include_recent and rows:
            # Normal casual conversation benefits from chronological context even
            # when the latest short sentence has little vocabulary overlap.
            # Keep at most three immediate safe pairs ahead of older matches.
            eligible = [row for row in rows if (not self.automatic or
                        (safe_turn(row[1]) and safe_turn(row[2])))]
            immediate = eligible[:min(3,limit)]
            picked = {row[0] for row in immediate}
            chosen = immediate + [row for row in chosen if row[0] not in picked][:limit-len(immediate)]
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
            if ((self.automatic and not safe_memory(message)) or topic not in message.casefold() or extract_fact(message) or memory_request(message) or explicit_save(message)
                    or companion_declaration(message) or retract_joke(message)
                    or context_mode(message) != "ordinary"):
                continue
            excerpts.append(" ".join(message.split())[:240])
            if len(excerpts) == 5:
                break
        return excerpts or self.semantic_topics(key, topic, 5)

    def prompt_history(self, key, query, max_messages, *, factual=False, profile_enabled=False, conversational=False):
        """Separate unverified prior answers from user statements.

        Name declarations are always omitted; other profile declarations are omitted when the structured profile is active:
        its latest value (or deletion) is authoritative. Raw history is retained
        until the user explicitly deletes it.
        """
        rows = self.relevant(key, query, max_messages, candidate_limit=500 if profile_enabled else 200,
                             include_recent=conversational and not factual)
        history, user_context = [], []
        for user, assistant in zip(rows[::2], rows[1::2]):
            fact = extract_fact(user["content"])
            if self.automatic and (not safe_turn(user["content"]) or not safe_turn(assistant["content"])):
                continue
            if (companion_declaration(user["content"]) or memory_request(user["content"]) or explicit_save(user["content"])
                    or retract_joke(user["content"]) or (fact and (profile_enabled or fact[0] == "name"))):
                continue
            if not followup(query) and context_mode(query) == "ordinary" and context_mode(user["content"]) != "ordinary":
                continue
            if factual and not followup(query):
                user_context.append(user["content"][:400])
            else:
                history.extend((user, assistant))
        return history, user_context

    def append(self, key, user_message, assistant_message):
        if self.automatic:
            if (not self.profile_enabled(key) or self.opted_out(key)
                or not isinstance(user_message,str) or not isinstance(assistant_message,str)
                or len(user_message)>1200 or len(assistant_message)>10000
                or PRIVATE.search(user_message) or PRIVATE.search(assistant_message)):
                return
            # Preserve bounded excerpts of lengthy safe answers; check the entire
            # original for sensitive material before truncating.
            assistant_message = assistant_message if len(assistant_message)<=4000 else assistant_message[:3986]+" [excerpt]"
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
            conn.execute("DELETE FROM speech_choices WHERE channel_id=? AND user_id=?",scope)
            conn.execute("DELETE FROM morning_subscriptions WHERE channel_id=? AND user_id=?",scope)
            conn.execute("DELETE FROM learning_feedback WHERE channel_id=? AND user_id=?",scope)
            conn.execute("DELETE FROM research_receipts WHERE channel_id=? AND user_id=?",scope)
            conn.execute("DELETE FROM companion_episodes WHERE channel_id=? AND user_id=?", scope)
            conn.execute("DELETE FROM companion_reminders WHERE channel_id=? AND user_id=?", scope)
            conn.execute("DELETE FROM personal_facts WHERE channel_id=? AND user_id=?", scope)
            conn.execute("DELETE FROM personal_profiles WHERE channel_id=? AND user_id=?", scope)
            conn.execute("DELETE FROM memory_recovery_exclusions WHERE channel_id=? AND user_id=?",scope)
            return conn.execute("""
                DELETE FROM conversation_turns
                WHERE channel_id = ? AND user_id = ?
            """, tuple(map(str, key))).rowcount

