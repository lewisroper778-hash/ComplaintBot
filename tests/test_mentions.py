import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

from mentions import ExplicitMentions, parse_request


class MentionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 1000
        self.handler = ExplicitMentions(clock=lambda: self.now)
        self.guild = NS(id=1, members=[], query_members=AsyncMock())
        self.member = NS(id=123, guild=self.guild, bot=False, name="leo",
                         display_name="Léo Corcoran", global_name="Leo")
        self.guild.members = [self.member]
        self.guild.query_members.return_value = [self.member]
        self.channel = NS(id=11, permissions_for=lambda member: NS(view_channel=True))
        self.message = NS(guild=self.guild, channel=self.channel, mentions=[self.member],
                          author=NS(id=22, bot=False, display_name="Lew"))

    def test_commands_and_noncommands(self):
        for text in ("Dave, tell <@123> to shut up", "Dave tell Leo to shutup",
                     "Dave, @Leo and tell him to shut up", "Hey Dave, tag Leo and tell them to shut up!",
                     "<@999> tell Léo Corcoran to shut up"):
            self.assertEqual(parse_request(text, 999)[0], "quiet", text)
        self.assertEqual(parse_request("Dave, say hi to Leo"), ("hello", "Leo"))
        self.assertEqual(parse_request("Dave, ping Leo"), ("tag", "Leo"))
        self.assertEqual(parse_request("Dave, stop tagging me"), ("stop", ""))
        for text in ("Tell Leo to shut up", "What if Dave told Leo to shut up?",
                     'Dave, explain "tell Leo to shut up"', "Dave, tell Leo to shut up then tag everyone",
                     "<@888> tell Leo to shut up", "Dave, what's Leo doing?"):
            self.assertIsNone(parse_request(text, 999), text)

    async def test_native_mention_and_no_ai_lookup(self):
        result = await self.handler.respond(self.message, "quiet", "<@!123>")
        self.assertEqual(result.target_id, 123)
        self.assertIn("<@123> shut up mate", result.text)
        self.guild.query_members.assert_not_awaited()

    async def test_names_case_unicode_and_ambiguity(self):
        result = await self.handler.respond(self.message, "quiet", "LE\u0301O CORCORAN")
        self.assertEqual(result.target_id, 123)
        self.now += 150
        other = NS(id=555, guild=self.guild, bot=False, name="other", display_name="Léo Corcoran")
        self.guild.query_members.return_value = [self.member, other]
        result = await self.handler.respond(self.message, "quiet", "Léo Corcoran")
        self.assertIsNone(result.target_id)
        self.assertIn("More than one", result.text)

    async def test_no_mass_role_unknown_or_unverified_tags(self):
        for target in ("@everyone", "@here", "<@&123>", "<@123> <@456>", "missing", "<@456>"):
            result = await self.handler.respond(self.message, "quiet", target)
            self.assertIsNone(result.target_id, target)
            self.now += 10
        self.guild.query_members.side_effect = TimeoutError()
        result = await self.handler.respond(self.message, "tag", "Leo")
        self.assertIsNone(result.target_id)
        self.assertIn("actual @mention", result.text)

    async def test_no_hidden_or_bot_or_cross_guild_members(self):
        for member in (NS(**{**vars(self.member), "bot": True}),
                       NS(**{**vars(self.member), "guild": NS(id=2)})):
            self.message.mentions = [member]
            result = await self.handler.respond(self.message, "tag", "<@123>")
            self.assertIsNone(result.target_id)
            self.now += 10
        self.message.mentions = [self.member]
        self.channel.permissions_for = lambda member: NS(view_channel=False)
        self.assertIsNone((await self.handler.respond(self.message, "tag", "<@123>")).target_id)

    async def test_cooldowns_across_senders_and_opt_out(self):
        self.assertEqual((await self.handler.respond(self.message, "quiet", "<@123>")).target_id, 123)
        self.now += 11
        self.message.author.id = 33
        self.assertIsNone((await self.handler.respond(self.message, "quiet", "<@123>")).target_id)
        self.now += 120
        self.message.author.id = 123
        await self.handler.respond(self.message, "stop", "")
        self.message.author.id = 33
        self.assertIsNone((await self.handler.respond(self.message, "tag", "<@123>")).target_id)
        self.message.author.id = 123
        await self.handler.respond(self.message, "allow", "")
        self.now += 6
        self.message.author.id = 33
        self.assertEqual((await self.handler.respond(self.message, "tag", "<@123>")).target_id, 123)

    async def test_bot_delivery_is_whitelisted_and_no_inference(self):
        import bot
        instance = bot.DodgyDaveBot()
        instance.process_commands = AsyncMock()
        self.message.content = "Dave, tell <@123> to shut up"
        self.message.webhook_id = None
        self.message.reply = AsyncMock()
        with patch.object(bot, "COMPLAINT_CHANNEL_ID", 11), \
                patch.object(bot, "COOLDOWN_SECONDS", 0), \
                patch.object(bot, "ask_live", AsyncMock()) as ai:
            await instance.on_message(self.message)
        ai.assert_not_awaited()
        self.message.reply.assert_awaited_once()
        args, kwargs = self.message.reply.call_args
        self.assertIn("<@123>", args[0])
        self.assertFalse(kwargs["mention_author"])
        self.assertEqual(kwargs["allowed_mentions"].to_dict(), {"users": [123], "parse": []})
        self.assertEqual(instance.allowed_mentions.to_dict(), {"parse": []})


if __name__ == "__main__":
    unittest.main()
