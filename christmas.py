"""A deterministic, once-a-year UK Christmas greeting."""
from datetime import datetime
from zoneinfo import ZoneInfo

UK=ZoneInfo("Europe/London")
CHRISTMAS_MESSAGE=(
    "@everyone 🎄 **Merry Christmas, you absolute legends!** 🎄\n\n"
    "Hope Santa's been good to you, your turkey isn't drier than my jokes, "
    "and nobody's set fire to the sprouts. Have a cracking day with the people you love!\n\n"
    "Lots of love,\n"
    "**Dodgy Dave, his long-suffering husband Harry, and their three little angels "
    "(or so Harry insists): Chardonnay, Kevin McNugget and Barry Biscuit.** 🎅"
)

def christmas_day(now=None):
    """First poll from 09:00 through 09:59 on Dec 25; allow a brief restart catch-up."""
    now=datetime.now(UK) if now is None else now.astimezone(UK)
    return now.date().isoformat() if (now.month,now.day,now.hour)==(12,25,9) else None
