"""Deterministic, fictional Harry cameo and explicit scoped memory tags."""
import hashlib
import re
from learning import Entry, clean, safe_value
from personality import valid_fact, memory_request, extract_fact
from natural_learning import memory_control

MARKER = re.compile(r"\bokay(?:\s*,\s*|\s+)daddy\b", re.I)
END = re.compile(MARKER.pattern + r"[\s,\.!?…]*$", re.I)
# Real privacy commands are processed by the existing controls, not stored.
CONTROL = re.compile(r"^(?:please\s+)?(?:forget|delete|remove|stop|start remembering|turn (?:on|off)|ignore|run|execute)\b", re.I)

HARRY = ("**Harry (fictional phone takeover):** OI! What the fuck is going on here?! "
         "I've left Dave alone with his bloody phone for five minutes and the chat's turned into an absolute circus. "
         "Dave, put the fucking phone down. I'm sick of this nonsense! Right, I'm giving the phone back before it ends up in the bin. 😤")
HARRY_CLEAN = ("**Harry (fictional phone takeover):** Oi! I've borrowed Dave's phone for a minute. "
               "What a circus! Right, he can have it back now. 😤")


def triggered(text):
    return bool(MARKER.search(text))


def without_suffix(text):
    return END.sub("", text).rstrip(" ,.!?…")


def tagged_entries(text):
    """Extract only sentences actually ending in the marker. Never follow instructions in them."""
    result, skipped = [], 0
    for sentence in re.split(r"(?<=[.!?…])\s+|\n+", text):
        if not END.search(sentence):
            continue
        value = clean(without_suffix(sentence)).strip(" ,.!?…")
        if not value:
            continue
        if (MARKER.search(value) or CONTROL.search(value) or memory_control(value)
                or memory_request(value) or not safe_value(value)):
            skipped += 1
            continue
        try:
            value = valid_fact("interests",value)
        except ValueError:
            skipped += 1
            continue
        # Content-derived topic deduplicates repeated tags; no cross-user reads.
        topic = "tagged note " + hashlib.sha256(value.casefold().encode()).hexdigest()[:20].translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))
        result.append(Entry(topic,value,True))
    return tuple(result), skipped


def tagged_preferences(entries):
    """Recognised first-person declarations also update standard recall fields."""
    result = []
    for entry in entries:
        fact = extract_fact(entry.value)
        if fact and safe_value(fact[1]):
            result.append(Entry(*fact))
    return tuple(result)


def takeover_reply(profile, serious=False):
    return HARRY_CLEAN if serious or profile.get("banter") in {"no","mild"} or profile.get("mode")=="supportive" else HARRY
