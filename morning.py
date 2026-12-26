"""Private, low-resource daily greetings with natural-language consent."""
import hashlib
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from brain import plain

UK = ZoneInfo("Europe/London")
_OPENERS = (
    "Morning", "Good morning", "Rise and shine", "Hello, early bird",
    "A very good morning", "Morning sunshine", "Happy new day",
    "Wakey wakey", "Morning to you", "Top of the morning",
    "Here's to a good morning", "Hello and good morning",
)
_WISHES = (
    "Hope today treats you well.", "Wishing you a genuinely lovely day.",
    "May the kettle work and the day go smoothly.", "Hope there's something to smile about today.",
    "Take the day at your own pace.", "Here's hoping today is a good one.",
    "May your plans actually go to plan for once.", "Hope you get a moment to yourself today.",
)
_INTERESTS = (
    (r"\b(?:aviation|airbus|aircraft|boeing|cabin crew|flight sim)\b", "Hope it's clear skies and smooth landings."),
    (r"\b(?:fortnite|gaming|minecraft|valorant|games)\b", "If you get some gaming time, may the matchmaking be kind."),
    (r"\b(?:music|singing|guitar|piano)\b", "May the day's soundtrack be a good one."),
    (r"\b(?:cooking|baking|food)\b", "Hope there's something tasty on the cards today."),
    (r"\b(?:travel|holidays|travelling)\b", "Here's to a little adventure, even if it's close to home."),
)
_ALLOWED_FIELDS = ("interests", "hobby", "favourite_aircraft", "favourite_game", "favourite_music", "favourite_simulator", "occupation")

def greeting_choice(text):
    value = plain(text).casefold().replace("’", "'").strip(" .!?")
    value = re.sub(r"^(?:please |can you |could you )", "", value)
    if re.fullmatch(r"(?:stop|don't|do not) (?:sending |send )?(?:me )?(?:daily |personalised )?(?:good )?morning (?:messages|greetings)(?: please)?", value):
        return False
    if re.fullmatch(r"(?:send|start sending|give) me (?:a |daily |personalised )?(?:good )?morning (?:message|greeting)s?(?: (?:every morning|every day|daily|please))?", value):
        return True
    if re.fullmatch(r"(?:say|wish me) good morning every (?:day|morning)", value):
        return True
    return None

def morning_date(now=None):
    now = datetime.now(UK) if now is None else now.astimezone(UK)
    return now.date().isoformat() if 8 <= now.hour < 12 else None

def greeting(user, day, profile):
    """Never copy arbitrary memories into unsolicited messages. Rotate trusted templates."""
    date = datetime.fromisoformat(day).date()
    seed = int(hashlib.sha256(str(user).encode()).hexdigest()[:12], 16)
    offset = date.toordinal() + seed
    name = profile.get("name", "")
    name = name if re.fullmatch(r"[A-Za-z][A-Za-z '-]{0,29}", name) else ""
    title = _OPENERS[offset % len(_OPENERS)] + (", " + name if name else "") + "!"
    wish = _WISHES[(offset // len(_OPENERS) + offset) % len(_WISHES)]
    interests = " ".join(profile.get(k, "") for k in _ALLOWED_FIELDS).casefold()
    matches = [line for pattern, line in _INTERESTS if re.search(pattern, interests)]
    if matches:
        wish += " " + matches[offset % len(matches)]
    weekend = " Enjoy your weekend if you're off!" if date.weekday() >= 5 else ""
    return title + " " + wish + weekend + " ☀️"


# Public server greetings are independent of the existing opt-in private DMs
# and the annual Christmas video. A full cycle contains 768 unique greetings.
_PUBLIC_OPENERS = (
    "Good morning, everyone!", "Morning, you lovely lot!", "Rise and shine, gang!",
    "Happy morning, folks!", "Morning, sleepyheads!", "A very good morning to you all!",
    "Morning, legends!", "Hello from the land of the kettle!", "Good morning, team!",
    "Morning, squad!", "Wakey wakey, Discord!", "Morning, all you absolute stars!",
    "Hello, lovely people!", "Morning, wonderful humans!", "Good morning, crew!",
    "Here's to a fresh morning, everyone!", "Morning, gamers!", "Good morning, mates!",
    "Hello and good morning, gang!", "Morning, sunshine brigade!", "Good morning, lounge!",
    "Morning, early birds and late risers!", "Morning, fellow chaos enthusiasts!", "Happy new day, everyone!",
)
_PUBLIC_WISHES = (
    "Hope your day is kind to you, whatever you've got planned.",
    "May your tea be hot and your Wi-Fi be reliable.",
    "Here's to clear skies and smooth landings.",
    "Take things at your own pace; you've got this.",
    "Hope something genuinely lovely happens today.",
    "May your to-do list shrink and your snacks multiply.",
    "If you're working, hope the shift flies by.",
    "If you're off today, enjoy the peace and quiet.",
    "Here's hoping matchmaking sends you something other than chaos.",
    "May the kettle never run dry and your day go smoothly.",
    "Hope you get time for something that makes you smile.",
    "Small wins count just as much as the big ones.",
    "Whatever today brings, look after yourselves.",
    "Here's to good company and a nice bit of luck.",
    "May your alarm have been the worst part of your day.",
    "Hope the traffic behaves and the clouds clear.",
    "Wishing you a peaceful, productive, or delightfully lazy day.",
    "May all your flights be on time and your landings be smooth.",
    "Let's make today a good one, one cuppa at a time.",
    "Hope your breakfast is better than a soggy piece of toast.",
    "May your playlist be full of absolute tunes.",
    "If yesterday was rough, here's to a fresh start.",
    "Today's a new adventure, even if it only involves the sofa.",
    "Hope you find a moment to breathe and enjoy the little things.",
    "May your games save properly and your updates finish quickly.",
    "Here's to fewer surprises and more good news.",
    "Hope you have the energy for what matters to you.",
    "Make someone smile if you can, including yourself.",
    "May your coffee be strong and your plans pleasantly simple.",
    "Hope your day comes with at least one good laugh.",
    "Take care of each other and enjoy whatever the day brings.",
    "Whatever you're doing, I hope it goes brilliantly.",
)

def public_morning_date(now=None, clock="09:00"):
    """UK wall-clock scheduling, one-hour catch-up; never on Christmas Day."""
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock):
        return None
    now = datetime.now(UK) if now is None else now.astimezone(UK)
    if (now.month, now.day) == (12, 25):
        return None
    h, m = map(int, clock.split(":"))
    minutes = now.hour * 60 + now.minute
    return now.date().isoformat() if h*60+m <= minutes < min(1440,h*60+m+60) else None

def public_greeting(day, channel_id):
    """A coprime stride visits every combination before repeating; stable across restart."""
    size = len(_PUBLIC_OPENERS)*len(_PUBLIC_WISHES)
    offset = int(hashlib.sha256(str(channel_id).encode()).hexdigest()[:12],16)
    index = (datetime.fromisoformat(day).date().toordinal()*29+offset)%size
    return _PUBLIC_OPENERS[index%len(_PUBLIC_OPENERS)]+" "+_PUBLIC_WISHES[index//len(_PUBLIC_OPENERS)]+" ☀️"
