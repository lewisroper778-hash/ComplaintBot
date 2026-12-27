"""Regression cases from live Discord; no external services required."""
import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path

from collaboration_brain import (NEMOTRON, QWEN, model_roles, aircraft_options,
                                 focused_answer, PublicExchanges, review_image)
from chat_policy import chat_policy, followup
from ollama_client import InferenceSettings
from memory import ConversationMemory

QUESTION = "Dave are you more of an A318 or a A380?"


class CollaborationTests(unittest.IsolatedAsyncioTestCase):
    async def test_roles_and_choice_retries(self):
        self.assertEqual(model_roles(QWEN,NEMOTRON,QWEN),(NEMOTRON,QWEN))
        self.assertEqual(model_roles("custom","deep",QWEN),("custom","deep"))
        self.assertEqual(aircraft_options(QUESTION),("A318","A380"))
        ask = AsyncMock(side_effect=["Airbus 25A","Boeing A350"])
        answer = await focused_answer(ask,QUESTION,NEMOTRON)
        self.assertIn("A318",answer)
        self.assertNotIn("25A",answer)
        self.assertEqual(ask.await_count,2)
        self.assertTrue(followup("the what?"))
        self.assertTrue(chat_policy("the what?").use_history)
        self.assertEqual(InferenceSettings.from_env().queue_timeout,180)

    async def test_two_way_vision_and_memory_guard(self):
        ai = SimpleNamespace(model=NEMOTRON,resident_models=(NEMOTRON,QWEN),_admitted=0,
            loaded_models=AsyncMock(return_value={NEMOTRON,QWEN}),
            chat=AsyncMock(return_value="RECHECK: Is the registration actually legible?"),
            describe_image=AsyncMock(return_value="Registration is unreadable."))
        answer, models, status = await review_image(ai,None,QWEN,"PIXELS","Identify the aircraft","A320, guessed registration",lambda:1300)
        self.assertEqual(models,[QWEN,NEMOTRON,QWEN])
        self.assertEqual(answer,"Registration is unreadable.")
        self.assertNotIn("PIXELS",str(ai.chat.call_args))
        self.assertIn("PIXELS",str(ai.describe_image.call_args))
        ai.chat.reset_mock()
        answer, models, status = await review_image(ai,None,QWEN,"PIXELS","Identify aircraft","A320",lambda:700)
        self.assertEqual(models,[QWEN])
        ai.chat.assert_not_awaited()
        self.assertIn("deferred",status)

    async def test_review_not_resident_or_unrelated(self):
        ai=SimpleNamespace(model=NEMOTRON,resident_models=(NEMOTRON,QWEN),_admitted=0,
              loaded_models=AsyncMock(return_value={QWEN}), chat=AsyncMock(), describe_image=AsyncMock())
        await review_image(ai,None,QWEN,"PIXELS","Identify aircraft","A320",lambda:1300)
        ai.chat.assert_not_awaited()
        await review_image(ai,None,QWEN,"PIXELS","Describe","A red ball",lambda:1300)
        ai.chat.assert_not_awaited()

    async def test_public_scope(self):
        now=[0]
        cache=PublicExchanges(clock=lambda:now[0])
        cache.remember((11,22),QUESTION,"Airbus A318",shareable=True)
        cache.remember((11,24),"My favourite film","Private profile answer")
        self.assertEqual(cache.resolve((11,23),"airbus?", "Airbus A318",explicit=True,reference_owner=(11,22)),(QUESTION,"Airbus A318"))
        self.assertIsNone(cache.resolve((12,23),"airbus?", "Airbus A318",explicit=True,reference_owner=(11,22)))
        self.assertIsNone(cache.resolve((11,23),"the what?","Private profile answer",explicit=True,reference_owner=(11,24)))
        self.assertIsNone(cache.resolve((11,23),"the what?"))
        self.assertIsNone(cache.resolve((11,23),"airbus?", "Airbus A318",explicit=True,reference_owner=(11,24)))
        self.assertEqual(cache.resolve((11,22),"the what?"),(QUESTION,"Airbus A318"))
        cache.clear((11,22))
        self.assertIsNone(cache.resolve((11,23),"airbus?", "Airbus A318",explicit=True,reference_owner=(11,22)))
        cache.remember((11,22),QUESTION,"Airbus A318",shareable=True)
        now[0]=301
        self.assertIsNone(cache.resolve((11,22),"the what?"))

    async def test_discord_choice_and_followup_ignore_irrelevant_memory(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.memory.set_profile((11,22),True)
            b.memory.append((11,22),"A divorce and Fenix project","Unrelated story")
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            b.cloud.enabled=False
            def msg(q):
                return SimpleNamespace(content=q,author=SimpleNamespace(id=22,bot=False,display_name="Adam",name="Adam"),
                    channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=None,attachments=[],reply=AsyncMock())
            ask=AsyncMock(side_effect=["Airbus 25A","I'd pick the A318.","Sorry, I meant the A318."])
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"OLLAMA_MODEL",NEMOTRON),patch.object(bot,"DEEP_MODEL",QWEN),patch.object(bot,"ask_ollama",ask),patch.object(bot,"ask_live",AsyncMock()) as other:
                await b.on_message(msg(QUESTION))
                self.assertIn("A318",b.deliver.call_args.args[2])
                await b.on_message(msg("the what?"))
                self.assertIn("A318",b.deliver.call_args.args[2])
                self.assertIn(QUESTION,str(ask.call_args.args[0]))
                self.assertNotIn("divorce",str(ask.call_args_list))
                self.assertNotIn("Fenix",str(ask.call_args_list))
                self.assertEqual(ask.call_args.kwargs["model"],NEMOTRON)
                other.assert_not_awaited()

    async def test_discord_cross_member_explicit_reply_only(self):
        import bot
        @asynccontextmanager
        async def typing():
            yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b._connection.user=SimpleNamespace(id=99)
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            for uid in (22,23):
                b.memory.set_profile((11,uid),True)
            b.memory.append((11,22),"My private project","Hidden Fenix story")
            b.public_exchanges.remember((11,22),QUESTION,"Airbus A318",shareable=True)
            b.reply_owners[101]=(11,22)
            parent=SimpleNamespace(id=101,content="Airbus A318",author=SimpleNamespace(id=99),channel=SimpleNamespace(id=11))
            b.resolve_reply=AsyncMock(return_value=parent)
            b.deliver=AsyncMock()
            b.process_commands=AsyncMock()
            b.cloud.enabled=False
            ask=AsyncMock(return_value="I meant the A318, mate.")
            msg=SimpleNamespace(content="airbus 25A?",author=SimpleNamespace(id=23,bot=False,display_name="Lew",name="Lew"),
                channel=SimpleNamespace(id=11,typing=typing),webhook_id=None,reference=SimpleNamespace(),attachments=[],reply=AsyncMock())
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"COOLDOWN_SECONDS",0),patch.object(bot,"ADDRESS_ONLY",False),patch.object(bot,"OLLAMA_MODEL",NEMOTRON),patch.object(bot,"DEEP_MODEL",QWEN),patch.object(bot,"ask_ollama",ask):
                await b.on_message(msg)
                ask.assert_awaited_once()
                self.assertIn(QUESTION,str(ask.call_args.args[0]))
                self.assertNotIn("Fenix",str(ask.call_args.args[0]))
                self.assertEqual(b.memory.count((11,23)),0)
                b.clear_session_context((11,22))
                await b.on_message(msg)
                self.assertEqual(ask.await_count,1)
                self.assertIn("Which answer",b.deliver.call_args.args[2])

    async def test_research_text_keeps_nemotron_lead(self):
        import bot
        async def research(_client,_session,question,ask,*_):
            return await ask([{"role":"user","content":question}])
        with patch.object(bot,"OLLAMA_MODEL",NEMOTRON),patch.object(bot,"DEEP_MODEL",QWEN),patch.object(bot.bot,"session",object()),patch.object(bot,"research_response",research),patch.object(bot,"ask_ollama",AsyncMock(return_value="answer")) as ask:
            self.assertEqual(await bot.research_answer("Compare aircraft"),"answer")
            self.assertEqual(ask.call_args.kwargs["model"],NEMOTRON)
