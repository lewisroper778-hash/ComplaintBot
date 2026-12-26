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
    "May your tea be strong and your to-do list short.",
    "Here's to decent coffee and absolutely minimal nonsense.",
    "I hope something unexpectedly brilliant happens today.",
    "Go steady, and don't let the little things ruin your day.",
    "May your Wi-Fi behave and your plans survive contact with reality.",
    "Here's hoping the weather has a rare moment of competence.",
    "Whatever's on the agenda, take it one thing at a time.",
    "May your first brew be the best decision you make all morning.",
    "Hope the day brings more laughs than headaches.",
    "Here's to a day with fewer surprises than a dodgy satnav.",
    "May the kettle be quick and the queues be short.",
    "Hope you find a bit of time for whatever makes you happy.",
    "Let's hope today is pleasantly uneventful in all the right ways.",
    "May your socks match and your inbox leave you alone.",
    "I hope the day gives you a good excuse to laugh.",
    "Here's to getting things done without making a dramatic entrance.",
    "May your toast land butter-side up for once.",
    "Hope you get some proper peace and quiet when you need it.",
    "Let's give today a chance before declaring it a write-off.",
    "May the traffic behave itself for a change.",
    "Here's hoping your plans involve something worth looking forward to.",
    "Hope you make it through the morning with your sense of humour intact.",
    "May the next good thing be just around the corner.",
    "Have a lovely day, even if the alarm clock deserves a formal complaint.",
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
    return now.date().isoformat() if 9 <= now.hour < 12 else None

def greeting(user, day, profile):
    """Never copy arbitrary memories into unsolicited messages. Rotate trusted templates."""
    date = datetime.fromisoformat(day).date()
    seed = int(hashlib.sha256(str(user).encode()).hexdigest()[:12], 16)
    offset = date.toordinal() + seed
    name = profile.get("name", "")
    name = name if re.fullmatch(r"[A-Za-z][A-Za-z '-]{0,29}", name) else ""
    title = _OPENERS[offset % len(_OPENERS)] + (", " + name if name else "") + "!"
    wish = _WISHES[(offset // len(_OPENERS)) % len(_WISHES)]
    interests = " ".join(profile.get(k, "") for k in _ALLOWED_FIELDS).casefold()
    matches = [line for pattern, line in _INTERESTS if re.search(pattern, interests)]
    if matches:
        wish += " " + matches[offset % len(matches)]
    weekend = " Enjoy your weekend if you're off!" if date.weekday() >= 5 else ""
    return title + " " + wish + weekend + " ☀️"



def channel_greeting(channel, day):
    """Public greeting contains no personal information or mentions."""
    date = datetime.fromisoformat(day).date()
    seed = int(hashlib.sha256(("channel:" + str(channel)).encode()).hexdigest()[:12], 16)
    offset = date.toordinal() + seed
    openers = ("Morning, everyone", "Good morning, gang", "Rise and shine, folks",
               "Hello, lovely lot", "A very good morning to you all", "Morning, everybody",
               "Happy new day, team", "Wakey wakey, gang", "Morning to you all",
               "Top of the morning, everyone", "Here's to a good morning, folks", "Hello and good morning, team")
    return (openers[offset % len(openers)] + "! " +
            _WISHES[(offset // len(openers)) % len(_WISHES)] + " ☀️")
