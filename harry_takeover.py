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


def adam_target(author, configured_id="", username="adamtheduke_"):
    """Prefer an exact account ID; never match the mutable server display name."""
    if configured_id:
        return configured_id.isdecimal() and str(getattr(author,"id","")) == configured_id
    return str(getattr(author,"name","")).casefold() == username.casefold()


def adam_signoff(text):
    """Decorate ordinary prose without changing numbers, source URLs or code."""
    def decorate(line):
        if not line.strip() or re.search(r"https?://|^\s*(?:Sources:|\[\d+\]|\|)|`",line,re.I):
            return line
        # Decimal points have no following whitespace; do not split £1.10.
        parts = re.split(r"(?<=[.!?])(?=\s|$)",line)
        result=[]
        for part in parts:
            if not part.strip():
                result.append(part)
                continue
            if END.search(part):
                result.append(part)
                continue
            # Preserve inline Markdown closing delimiters and whitespace.
            core = part.rstrip()
            tail = part[len(core):]
            if not re.search(r"\w",core):
                result.append(part)
                continue
            result.append(core.rstrip(".!?") + ", Okay, Daddy." + tail)
        return "".join(result)
    chunks = re.split(r"(```[\s\S]*?(?:```|$))",text)
    return "".join(chunk if i%2 else "\n".join(decorate(line) for line in chunk.split("\n"))
                   for i,chunk in enumerate(chunks))
