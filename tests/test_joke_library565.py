import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from joke_library import POOLS, ALL, JokeRotation
from brain import JOKES, joke_category, quick_joke
from memory import ConversationMemory

class JokeLibraryTests(unittest.IsolatedAsyncioTestCase):
    def test_library_and_categories(self):
        self.assertEqual(len(JOKES),len(set(JOKES)))
        self.assertGreaterEqual(len(ALL),2400)
        for category in ("dad","dark","british","aviation","tech","funny"):
            self.assertGreaterEqual(len(POOLS[category]),240)
            self.assertEqual(joke_category(f"Dave, tell me a {category} joke"),category)
        self.assertEqual(joke_category("Dave, can you tell us a dark humour joke?"),"dark")
        self.assertIsNone(joke_category("Explain what dark humour means"))
        settings=SimpleNamespace(british_humour=80,friendliness=80)
        self.assertIn(quick_joke("tell me a dad joke",{},settings),POOLS["dad"])
        self.assertIsNone(quick_joke("tell me a dark joke",{},settings,["My dad died"]))

    def test_channel_rotation(self):
        rotation=JokeRotation(max_channels=2)
        pool=POOLS["dad"]
        answers=[rotation.choose(11,pool,choose=lambda x:x[0]) for _ in pool]
        self.assertEqual(len(set(answers)),len(pool))
        self.assertIn(rotation.choose(11,pool),pool)
        self.assertEqual(rotation.choose(12,pool,choose=lambda x:x[0]),pool[0])
        rotation.choose(13,pool)
        self.assertNotIn(11,rotation.seen)
        self.assertNotIn(11,rotation.recent_parts)

    async def test_discord_routes_without_inference(self):
        import bot
        @asynccontextmanager
        async def typing(): yield
        with TemporaryDirectory() as folder:
            b=bot.DodgyDaveBot()
            b.memory=ConversationMemory(Path(folder)/"memory.db",automatic=True)
            b.memory.initialize()
            b.process_commands=AsyncMock()
            m=SimpleNamespace(content="Dave, tell me a dad joke",author=SimpleNamespace(id=22,bot=False,name="tester",display_name="Tester"),channel=SimpleNamespace(id=11,typing=typing),reference=None,webhook_id=None,attachments=[],reply=AsyncMock(return_value=SimpleNamespace(id=777)))
            with patch.object(bot,"COMPLAINT_CHANNEL_ID",11),patch.object(bot,"ADDRESS_ONLY",True),patch.object(bot,"COOLDOWN_SECONDS",60),patch.object(bot,"INSTANT_BANTER",True),patch.object(bot,"ask_ollama",AsyncMock()) as ask,patch.object(bot,"ask_live",AsyncMock()) as live:
                await b.on_message(m)
                first=m.reply.call_args.args[0]
                self.assertIn(first,POOLS["dad"])
                await b.on_message(m)
                self.assertNotEqual(m.reply.call_args.args[0],first)
                self.assertIn(m.reply.call_args.args[0],POOLS["dad"])
                self.assertIn("local joke library",b.monitor.last_answer((11,22)))
                ask.assert_not_awaited()
                live.assert_not_awaited()
