"""Deterministic utilities and small-model companion context (no external services)."""
import re
import time
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from personality import valid_fact, banter_decision

UK = "Europe/London"
_ZONES = {"uk": UK, "london": UK, "utc": "UTC", "new york": "America/New_York",
          "tokyo": "Asia/Tokyo", "paris": "Europe/Paris", "sydney": "Australia/Sydney",
          "reykjavik": "Atlantic/Reykjavik", "iceland": "Atlantic/Reykjavik"}
_UNITS = {"km": ("distance", Decimal("1000")), "m": ("distance", Decimal(1)),
          "miles": ("distance", Decimal("1609.344")), "mi": ("distance", Decimal("1609.344")),
          "nm": ("distance", Decimal(1852)), "nmi": ("distance", Decimal(1852)), "cm": ("distance", Decimal("0.01")), "mm": ("distance", Decimal("0.001")), "ft": ("distance", Decimal("0.3048")),
          "kg": ("mass", Decimal(1)), "lb": ("mass", Decimal("0.45359237")),
          "lbs": ("mass", Decimal("0.45359237")), "g": ("mass", Decimal("0.001")),
          "knots": ("speed", Decimal("1.852")), "kt": ("speed", Decimal("1.852")), "kts": ("speed", Decimal("1.852")), "km/h": ("speed", Decimal(1)),
          "mph": ("speed", Decimal("1.609344")), "m/s": ("speed", Decimal("3.6"))}


def local_now(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(UK))


def utility(text, now=None):
    """Only complete recognised requests. None means normal chat routing."""
    text = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I).rstrip("?").strip()
    now = now or datetime.now(timezone.utc)
    if re.fullmatch(r"(?:what(?:'s| is)? (?:the )?)?(?:time|date)(?: (?:is it|now|today))?(?: in (?:the )?(?:uk|london))?", text, re.I) or re.fullmatch(r"what day is it(?: today)?", text, re.I):
        return local_now(now).strftime("%A, %d %B %Y, %H:%M %Z (UK)")
    m = re.fullmatch(r"(?:what(?:'s| is)? (?:the )?)?time(?: is it)? in (.{1,40})", text, re.I)
    if m:
        zone = _ZONES.get(m[1].casefold(), m[1])
        try:
            if "/" not in zone and zone != "UTC":
                return None
            return now.astimezone(ZoneInfo(zone)).strftime("%A, %d %B %Y, %H:%M %Z") + f" ({zone})"
        except (ZoneInfoNotFoundError, ValueError):
            return None
    m = re.fullmatch(r"(?:convert )?([+-]?\d{1,12}(?:\.\d{1,6})?)\s*([a-z/]+) (?:to|in) ([a-z/]+)", text, re.I)
    if m:
        n, src, dst = m.groups()
        src, dst = src.lower(), dst.lower()
        if src in _UNITS and dst in _UNITS and _UNITS[src][0] == _UNITS[dst][0]:
            value = Decimal(n) * _UNITS[src][1] / _UNITS[dst][1]
        elif src in {"c", "f"} and dst in {"c", "f"}:
            value = Decimal(n)
            if src != dst:
                value = value * Decimal(9) / 5 + 32 if src == "c" else (value - 32) * 5 / 9
        else:
            return None
        return f"{n} {src} = **{Decimal(format(value, '.8g')):f} {dst}**"
    # Constant-speed arithmetic, not flight planning.
    m = re.fullmatch(r"(?:how long (?:would|will) it take to travel|travel time for) ([0-9]{1,8}(?:\.\d{1,4})?)\s*(nm|nmi|km|miles) at ([0-9]{1,6}(?:\.\d{1,4})?)\s*(knots|kt|kts|km/h|mph)", text, re.I)
    if m:
        distance, length_unit, speed, speed_unit = m.groups()
        if Decimal(speed) <= 0:
            return "Speed must be greater than zero."
        km = Decimal(distance) * _UNITS[length_unit.lower()][1] / Decimal(1000)
        km_per_hour = Decimal(speed) * _UNITS[speed_unit.lower()][1]
        minutes = int((km / km_per_hour * 60).quantize(Decimal("1")))
        hours, remainder = divmod(minutes, 60)
        return f"**{hours}h {remainder}m** at constant speed, excluding stops, wind or other delays."
    m = re.fullmatch(r"(?:add )?([+-]?\d{1,5}) days (?:to|after) (\d{4}-\d{2}-\d{2})", text, re.I)
    if m:
        try:
            target = date.fromisoformat(m[2]) + timedelta(days=int(m[1]))
            return "**" + target.strftime("%A, %d %B %Y") + "**"
        except (ValueError, OverflowError):
            return "That date is outside the supported range."
    m = re.fullmatch(r"(?:how many )?days (?:between (\d{4}-\d{2}-\d{2}) and (\d{4}-\d{2}-\d{2})|until (\d{4}-\d{2}-\d{2}))", text, re.I)
    if m:
        try:
            start = date.fromisoformat(m[1]) if m[1] else local_now(now).date()
            end = date.fromisoformat(m[2] or m[3])
            return f"**{(end-start).days} days** from {start.isoformat()} to {end.isoformat()}."
        except ValueError:
            return "That date isn't valid. Use YYYY-MM-DD."
    return None


def episode_text(topic, detail):
    # Same non-sensitive filter as explicit profile preferences. No inferred dossiers.
    return valid_fact("interests", topic), valid_fact("interests", detail)


def reminder_text(text):
    text = " ".join(text.split())
    if not text or len(text) > 200 or re.search(r"<[@#]|@everyone|@here|https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}", text, re.I):
        raise ValueError("Use a short reminder without mentions, links or contact details (max 200 characters).")
    # Validate in chunks with the existing non-sensitive profile policy.
    for word in text.split():
        if len(word) > 100:
            raise ValueError("Reminder is too long.")
    # Apply the full value policy to the complete text without its 100-char cap.
    from personality import _PROHIBITED
    if _PROHIBITED.search(text):
        raise ValueError("Please don't store sensitive information in reminders.")
    return text


def companion_instruction(text, profile, recent, elapsed=None, intent="chat"):
    decision = banter_decision(text, profile, recent, intent)
    if decision.mode == "serious":
        return "Acknowledge feelings without assuming them. Offer practical help; no diagnosis, no jokes, no pressure."
    if decision.mode == "clean":
        return "Be gentle and listen; no teasing or unsolicited advice."
    if decision.mode == "straight":
        return "Be practical and precise; give actionable steps when needed. Avoid filler."
    if re.search(r"\b(?:passed|got the job|finally won|great news|excited|celebrate)\b", text, re.I):
        return "Celebrate the user's news naturally; do not claim you witnessed it."
    if re.search(r"\b(?:annoyed|frustrated|fed up|raging|lost .*games)\b", text, re.I):
        return "Acknowledge frustration; a light joke about the situation can help if appropriate, then offer help if useful."
    if profile.get("mode") == "concise":
        return "Keep replies brief unless asked for detail."
    return "Continue naturally, without forced greetings, names or questions. No invented experiences."


def natural_reminder(text):
    """Explicit opt-in only; no fuzzy scheduling or inference-based actions."""
    text = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    match = re.fullmatch(r"remind me in (\d{1,5}) (minute[s]?|hour[s]?|day[s]?) to (.+)", text, re.I)
    if not match:
        return None
    amount, unit, detail = match.groups()
    minutes = int(amount) * {"minute":1,"hour":60,"day":1440}[unit.lower().rstrip("s")]
    if not 1 <= minutes <= 43200:
        raise ValueError("Choose a reminder between 1 minute and 30 days.")
    return minutes, reminder_text(detail)


def natural_episode(text):
    """Require an explicit topic and event, with no automatic profile inference."""
    text = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    match = re.fullmatch(r"remember (?:this )?event:\s*([^=]{1,100})\s*=\s*(.{1,100})", text, re.I)
    return episode_text(*match.groups()) if match else None
