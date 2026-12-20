"""Explicit, single-member mentions. Never trust generated text to select a ping."""
import asyncio
import logging
import re
import time
import unicodedata
from dataclasses import dataclass

_LOG = logging.getLogger(__name__)
_PREFIX = r"(?:(?:hey\s+)?dave[,!:\s]+|<@!?{bot_id}>[,!:\s]+)"
_TELL = re.compile(r"(?:please\s+)?tell\s+(.+?)\s+to\s+shut\s*up(?:\s+(?:mate|please))?[.!?]*", re.I)
_TAG_TELL = re.compile(r"(?:please\s+)?(?:tag\s+|ping\s+|mention\s+)?(@.+?|<@!?\d+>|.+?)\s+and\s+tell\s+(?:them|him|her)\s+to\s+shut\s*up[.!?]*", re.I)
_TAG = re.compile(r"(?:please\s+)?(?:tag|ping|mention)\s+(.+?)[!?]*", re.I)
_HELLO = re.compile(r"(?:please\s+)?say\s+(?:hello|hi)\s+to\s+(.+?)[!?]*", re.I)
_NATIVE = re.compile(r"<@!?(\d{1,20})>")
_STOP = re.compile(r"(?:please\s+)?(?:stop (?:tagging|pinging|mentioning) me|don['’]t (?:tag|ping|mention) me)[.!?]*", re.I)
_ALLOW = re.compile(r"(?:please\s+)?allow (?:tags|mentions|pings|tagging me|pinging me|mentioning me)[.!?]*", re.I)


def _name(value):
    return unicodedata.normalize("NFC", value).casefold()


def parse_request(text, bot_id=0):
    """Only an explicitly addressed, whole-message command can notify anyone."""
    prefix = re.match(_PREFIX.format(bot_id=bot_id), text.strip(), re.I)
    if not prefix:
        return None
    body = text.strip()[prefix.end():]
    if _STOP.fullmatch(body):
        return "stop", ""
    if _ALLOW.fullmatch(body):
        return "allow", ""
    for operation, pattern in (("quiet", _TELL), ("quiet", _TAG_TELL),
                               ("hello", _HELLO), ("tag", _TAG)):
        result = pattern.fullmatch(body)
        if result:
            return operation, result[1].strip()
    return None


@dataclass(frozen=True)
class MentionReply:
    text: str
    target_id: int | None = None


class ExplicitMentions:
    """Resolve a member in the originating guild; throttle notifications locally."""
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.sent = {}
        self.opted_out = set()

    async def resolve(self, message, raw):
        guild = message.guild
        native = _NATIVE.fullmatch(raw)
        if native:
            # Only accept an actual user mentioned on this Discord message.
            matches = {m.id: m for m in message.mentions if m.id == int(native[1])}
        else:
            name = unicodedata.normalize("NFC", raw.removeprefix("@").strip())
            if (not name or len(name) > 100 or _name(name) in {"everyone", "here", "all"}
                    or any(c in name for c in "<>@\n\r") or any(ord(c) < 32 for c in name)):
                return None, "One real server member at a time, mate. No roles or mass mentions."
            # Query Discord, not the AI. A cache alone cannot establish uniqueness.
            try:
                found = await asyncio.wait_for(guild.query_members(query=name, limit=100, cache=False), timeout=5)
            except Exception:
                _LOG.info("Discord member lookup unavailable; requesting native mention")
                return None, "I couldn't check that name. Use Discord's actual @mention so I know who you mean."
            if len(found) >= 100:
                return None, "Too many matches. Use Discord's actual @mention, please."
            matches = {}
            for member in (*found, *guild.members):
                names = (member.name, member.display_name, getattr(member, "global_name", None))
                if any(n and _name(n) == _name(name) for n in names):
                    matches[member.id] = member
        if len(matches) != 1:
            if matches:
                return None, "More than one member matches. Use Discord's actual @mention, please."
            return None, "Couldn't find that member. Use Discord's actual @mention, please."
        member = next(iter(matches.values()))
        if (getattr(getattr(member, "guild", None), "id", None) != guild.id
                or member.bot or not message.channel.permissions_for(member).view_channel):
            return None, "I can only tag a human member who can see this channel."
        return member, None

    async def respond(self, message, operation, target):
        guild = getattr(message, "guild", None)
        if guild is None:
            return MentionReply("This only works in a server channel.")
        key = (guild.id, message.author.id)
        if operation == "stop":
            self.opted_out.add(key)
            return MentionReply("Got it. I won't tag you again this session unless you allow mentions.")
        if operation == "allow":
            self.opted_out.discard(key)
            return MentionReply("Okay, explicit mentions are allowed for you again.")
        # Reserve a short lookup cooldown even when a lookup fails.
        now = self.clock()
        self.sent = {k: expiry for k, expiry in self.sent.items() if expiry > now}
        lookup = ("lookup", *key)
        if lookup in self.sent:
            return MentionReply("Give me a moment before asking for another tag.")
        self.sent[lookup] = now + 5
        member, error = await self.resolve(message, target)
        if error:
            return MentionReply(error)
        if (guild.id, member.id) in self.opted_out:
            return MentionReply("I'll leave that person alone, mate.")
        now = self.clock()
        limits = {("sender", *key): 30, ("target", guild.id, member.id): 120,
                  ("guild", guild.id): 10}
        if any(self.sent.get(k, 0) > now for k in limits):
            return MentionReply("Easy, mate. I'm not a notification spam machine.")
        # No awaits between checking and reserving the guild/sender/target cooldowns.
        self.sent.update({k: now + delay for k, delay in limits.items()})
        message_text = {
            "quiet": "shut up mate, even my CPU needs a tea break. 😂",
            "hello": "alright mate! Dave reporting for duty. 👋",
            "tag": "you've been summoned, mate. 👋",
        }[operation]
        return MentionReply(f"<@{member.id}> {message_text}", member.id)
