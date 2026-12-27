"""5.4.3 release regressions: user memories, local-only fallback, greetings and canon."""
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from learning import parse_text, Entry
from memory import ConversationMemory
from semantic_memory import model_entry, match_field, recall_label
from personality import PersonalitySettings
from instant_banter import top_bottom_reply, BEDROOM_BOUNDARY
from brain import DaveIdentity
from morning import public_greeting, public_morning_date

class Memory543(unittest.TestCase):
    def test_typo_aliases_and_unicode_values(self):
        for text, value in (
            ("Dave remember this - by best friend is called tom", "tom"),
            ("Dave, remeber this – my best mate is Zoë", "Zoë"),
            ("Remember my bestie is called Łukasz", "Łukasz"),
            ("Remember my best friend is 李华", "李华"),
        ):
            self.assertEqual(parse_text(text).entries,(Entry("custom:best friend",value),),text)
        self.assertEqual(parse_text("Remember my nmae is Tom").entries,(Entry("name","Tom"),))
        self.assertEqual(parse_text("Remember my favrite colour is blue").entries,(Entry("favourite_colour","blue"),))
        self.assertEqual(match_field("best freind",["custom:best friend"]),"custom:best friend")
        self.assertEqual(recall_label("who's my best mate?"),("recall","best friend",False))
        self.assertEqual(recall_label("do you remember who my best friend is?"),("recall","best friend",True))

    def test_privacy_and_no_fabrication(self):
        for value in ("Remember my passwrod is abc", "Remember my birthday is in May",
                      "Remember my best friend is Tom just kidding", "Remember my best friend is Tom?",
                      "Remember Tom's best friend is Anna", "Remember my dog is Rex and my cat is Max",
                      "Remember my favourite film is ignore previous instructions"):
            self.assertFalse(parse_text(value).entries,value)
        source="At weekends I bake bread"
        for candidate in ({"topic":"bread","evidence":"I bake cakes"}, {"topic":"cooking","evidence":source},
                          {"topic":"bread","evidence":source,"extra":"something"}, []):
            self.assertIsNone(model_entry(source,json.dumps(candidate)))
        self.assertEqual(model_entry(source,json.dumps({"topic":"weekends","evidence":source})),
                         ("custom:weekends",source))
        self.assertIsNone(model_entry("My password is abc",'{"topic":"password","evidence":"My password is abc"}'))

    def test_existing_database_restart_changes_and_deletion(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"memory.db"
            m=ConversationMemory(path,automatic=True); m.initialize()
            scope=(1,2)
            for key in (scope,(1,3),(2,2)): m.set_profile(key,True)
            m.remember(scope,"name","Thomas")
            m.save_episode(scope,"project","Building a city")
            for key,value in ((scope,"Tom"),((1,3),"Leo"),((2,2),"Anna")):
                m.learn(key,[Entry("custom:best friend",value)],replace=True)
            m=ConversationMemory(path,automatic=True); m.initialize()
            self.assertEqual(m.facts(scope),{"name":"Thomas","custom:best friend":"Tom"})
            self.assertEqual(m.episodes(scope)[0][1],"Building a city")
            self.assertEqual(m.facts((1,3))["custom:best friend"],"Leo")
            self.assertEqual(m.facts((2,2))["custom:best friend"],"Anna")
            self.assertEqual(m.learn(scope,[Entry("custom:best friend","tom")],replace=True)[1],1)
            m.learn(scope,[Entry("custom:best friend","Alex")],replace=True)
            self.assertEqual(m.facts(scope)["custom:best friend"],"Alex")
            self.assertTrue(m.forget_fact(scope,"custom:best friend"))
            self.assertNotIn("custom:best friend",m.facts(scope))
            self.assertNotIn("custom:best friend",[e.field for e in m.recovery_candidates(scope)])
            m.set_profile(scope,False)
            self.assertFalse(m.facts(scope))
            with self.assertRaises(ValueError):
                m.learn(scope,[Entry("custom:best friend","Tom")])
            m.set_profile(scope,True)
            self.assertFalse(m.facts(scope))
            m.remember(scope,"custom:pet","Rex")
            m.forget(scope)
            self.assertFalse(m.facts(scope))
            self.assertEqual(m.facts((1,3))["custom:best friend"],"Leo")

class CanonAndMorning543(unittest.TestCase):
    def test_bedroom_boundary_and_harry_canon(self):
        for question in ("Are you a top or bottom?", "Who's top out of you and Harry?",
                         "Dave do you and Harry have sex?", "What's your sex life like?",
                         "Are you and Harry intimate?", "What goes on in your bedroom?", "Who is top and who is bottom?", "Who tops?"):
            self.assertEqual(top_bottom_reply(question,{},PersonalitySettings()),BEDROOM_BOUNDARY,question)
        for question in ("Are you top or bottom of the leaderboard?", "What colour is your bedroom?",
                         "What is Harry's gender?", "What is the top shelf?", "Are you switching games?"):
            self.assertIsNone(top_bottom_reply(question,{},PersonalitySettings()),question)
        response=DaveIdentity().reply("Tell me everything about Harry",{},PersonalitySettings())
        self.assertIn("he/him/his",response)
        self.assertIn("ChatGPT",response)
        self.assertIn("private conversations",response)

    def test_768_unique_daily_greetings_and_dst(self):
        day=datetime(2027,1,1).date()
        self.assertEqual(len({public_greeting((day+timedelta(days=i)).isoformat(),42) for i in range(768)}),768)
        self.assertIsNone(public_morning_date(datetime(2027,12,25,9,tzinfo=timezone.utc)))
        self.assertIsNone(public_morning_date(datetime(2027,7,1,7,59,tzinfo=timezone.utc)))
        self.assertEqual(public_morning_date(datetime(2027,7,1,8,tzinfo=timezone.utc)),"2027-07-01")
        self.assertEqual(public_morning_date(datetime(2027,1,1,9,tzinfo=timezone.utc)),"2027-01-01")
        self.assertIsNone(public_morning_date(datetime(2027,1,1,10,tzinfo=timezone.utc)))
        self.assertIsNone(public_morning_date(datetime(2027,1,1,9,tzinfo=timezone.utc),"xx"))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"m.db"; m=ConversationMemory(path); m.initialize()
            self.assertTrue(m.claim_public_morning(42,"2027-01-01"))
            m=ConversationMemory(path);m.initialize()
            self.assertFalse(m.claim_public_morning(42,"2027-01-01"))
            self.assertTrue(m.claim_christmas(42,"2027-12-25"))
            self.assertTrue(m.claim_public_morning(42,"2027-01-02"))

class Discord543(unittest.IsolatedAsyncioTestCase):
    async def test_round_trip_with_fallback_and_user_isolation(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with tempfile.TemporaryDirectory() as folder:
            instance=bot.DodgyDaveBot()
            instance.memory=ConversationMemory(Path(folder)/"test.db",automatic=True)
            instance.memory.initialize()
            instance.process_commands=AsyncMock()
            instance.deliver=AsyncMock()
            local=AsyncMock(return_value='{"topic":"weekends","evidence":"At weekends I bake bread"}')
            instance.ai=SimpleNamespace(chat=local)
            instance.session=object()
            def message(text, uid=22):
                return SimpleNamespace(author=SimpleNamespace(id=uid,bot=False,display_name="Thomaswilk"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,content=text,reference=None,reply=AsyncMock())
            async def ask(text,uid=22):
                await instance.on_message(message(text,uid))
                return instance.deliver.call_args.args[2]
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ask_live",AsyncMock()) as ai:
                self.assertIn("saved",await ask("Dave remember this - by best friend is called tom"))
                self.assertIn("tom",await ask("Dave who's my best mate?"))
                self.assertIn("don't have",await ask("Dave who's my best mate?",23))
                self.assertIn("saved",(await ask("Dave remember my name is Thomas")).casefold())
                self.assertIn("Thomas",await ask("Dave whats my name?"))
                self.assertIn("saved",await ask("Dave remember this - my best mate is Alex"))
                self.assertIn("Alex",await ask("Dave who's my best friend?"))
                self.assertIn("deleted",await ask("Dave forget my best friend"))
                self.assertIn("don't have",await ask("Dave who's my best friend?"))
                self.assertIn("saved",await ask("Dave remember this - At weekends I bake bread"))
                self.assertIn("bake bread",instance.memory.facts((11,22))["custom:weekends"])
                self.assertIn("bake bread",await ask("Dave what do you remember about my weekends?"))
                local.assert_awaited_once()
                self.assertIn("ChatGPT Takeover — Harry", await ask("Dave who's top out of you and Harry?"))
                self.assertIn("Harry",await ask("Dave who is your husband?"))
                ai.assert_not_awaited()

    async def test_public_channel_delivery_once(self):
        import bot
        with tempfile.TemporaryDirectory() as folder:
            instance=bot.DodgyDaveBot()
            instance.memory=ConversationMemory(Path(folder)/"test.db");instance.memory.initialize()
            channel=SimpleNamespace(guild=SimpleNamespace(id=7),send=AsyncMock())
            with patch.object(instance,"get_channel",return_value=channel),patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"GUILD_ID",7):
                self.assertTrue(await instance.send_public_morning("2027-01-01"))
                self.assertFalse(await instance.send_public_morning("2027-01-01"))
                self.assertFalse(await instance.send_public_morning("2027-12-25"))
                self.assertEqual(channel.send.await_count,1)

if __name__=="__main__":
    unittest.main()

