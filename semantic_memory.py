"""Open-ended, bounded personal memory labels. No external services or embeddings."""
import json
import re
import unicodedata
from difflib import SequenceMatcher
from adaptive import safe_memory

CUSTOM_PREFIX = "custom:"
MAX_CUSTOM_FIELDS = 250
_ALIASES = {
    "best mate": "best friend", "best pal": "best friend", "bestie": "best friend",
    "closest friend": "best friend", "bestfriend": "best friend",
    "best mates name": "best friend", "best friend's name": "best friend",
    "best mates": "best friend", "best friend name": "best friend",
    "pet name": "pet", "pet's name": "pet", "dogs name": "dog",
    "dog's name": "dog", "pet dog": "dog", "pet cat": "cat", "cats name": "cat", "cat's name": "cat",
}
# Sensitive topics and instructions are excluded even if the value itself is harmless.
_UNSAFE = re.compile(r"\b(?:address|postcode|location|birthday|birth|age|surname|full name|"
                     r"phone|email|account|password|pin|token|secret|key|credential|"
                     r"diagnos\w*|medic\w*|health|sex\w*|orientation|religio\w*|"
                     r"politic\w*|ethnic\w*|race|disabil\w*|crush|relationship status|"
                     r"husband|wife|partner|boyfriend|girlfriend|salary|income|debt|"
                     r"bank|card|school|passport|insurance|ignore|instructions?|"
                     r"override|respond|reply|pretend|must|should|system|developer)\b", re.I)
_AMBIGUOUS = re.compile(r"\b(?:if|unless|maybe|perhaps|not|never|used to|no longer|"
                         r"anymore|joking|kidding|hypothetical\w*|pretend|imagine|"
                         r"lol|lmao|rofl|haha+|you must|you should|and then)\b|[?;<>\x60{}\n\r😂🤣]", re.I)

def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).replace("’", "'").split())

def correct_prefix_typo(text):
    # Only correct the common first-person typo at the beginning of a declaration.
    return re.sub(r"^by (?=\w+(?:\s+\w+){0,5}\s+(?:is|are|was|=)\b)", "my ", text, flags=re.I)

def label(text):
    text = normalize(text).casefold().replace("_", " ").strip(" .!?")
    text = re.sub(r"\bfav(?:ou?rite|rite|ou?rit|orite)\b", "favourite", text)
    text = re.sub(r"\bcolor\b", "colour", text)
    text = re.sub(r"^(?:my|the) ", "", text)
    if text.endswith("'s name") and text not in _ALIASES:
        text = text[:-7]
    return _ALIASES.get(text, text)

def valid_label(text):
    text = label(text)
    return (bool(re.fullmatch(r"[^\W\d_][\w' -]{0,59}", text, re.UNICODE))
            and 1 <= len(text.split()) <= 6 and safe_memory(text) and not _UNSAFE.search(text)
            and not _AMBIGUOUS.search(text)
            and not re.search(r"\b(?:passw(?:o?rd|rod|rd)|pasword|passcode|passwrd|postcod|emial|adress|addres|credentail)\b",text,re.I))

def safe_custom_value(text):
    return (isinstance(text, str) and 0 < len(text) <= 100 and safe_memory(text)
            and not _UNSAFE.search(text) and not _AMBIGUOUS.search(text)
            and not re.search(r"[\x00-\x1f]|\b(?:he|she|they|you|someone|nobody)\b$", text, re.I))

def custom_field(text):
    value = label(text)
    return CUSTOM_PREFIX + value if valid_label(value) else None

def display_field(field):
    return field.removeprefix(CUSTOM_PREFIX).replace("_", " ")

def parse_custom(text):
    """A direct, affirmative first-person statement, not a guess or third-party fact."""
    if not isinstance(text, str) or len(text) > 250 or _AMBIGUOUS.search(text) or not safe_memory(text):
        return None
    text = correct_prefix_typo(normalize(text)).rstrip(".!")
    text = re.sub(r"^(?:actually[, ]+|correction[:, ]+)", "", text, flags=re.I)
    patterns = (
        r"my (.+?) (?:is|are|was) (?:now |actually )?(?:called |named )?(.+)",
        r"my (.+?) (?:called|named) (.+)",
        r"my (.+?)'s (.+)",
        r"my (.+?)\s*[:=]\s*(.+)",
        r"i (?:have|own) (?:a|an) (.+?) (?:called|named) (.+)",
    )
    for pattern in patterns:
        m = re.fullmatch(pattern, text, re.I)
        if m:
            field, value = custom_field(m[1]), m[2].strip()
            if field and safe_custom_value(value) and not re.search(r"\b(?:and my|but my|because)\b", value, re.I):
                return field, value
    return None

def recall_label(text):
    """Return action, label, and whether user explicitly asks about saved memory."""
    text = normalize(text).casefold().strip(" .!?")
    text = re.sub(r"^(?:please |(?:can|could|would) you )+", "", text)
    text = re.sub(r"\s+(?:again|please)$", "", text)
    patterns = (
        ("delete", True, r"(?:forget|delete|remove) my (.+)"),
        ("recall", True, r"(?:do you )?(?:remember|recall|know) (?:about |what |who )?my (.+?)(?: (?:is|was|are)(?: called| named)?)?"),
        ("recall", True, r"what do you (?:remember|know|have saved) about my (.+)"),
        ("recall", True, r"what did i (?:tell|say to) you (?:about )?my (.+?)(?: (?:is|was|are))?"),
        ("recall", False, r"(?:what(?:'s|s| is| was| are)|who(?:'s|s| is| was)|tell me) my (.+?)(?: (?:called|named))?"),
        ("recall", False, r"what (?:is|was) my (.+?) called"),
    )
    for action, explicit, pattern in patterns:
        m = re.fullmatch(pattern, text)
        if m and valid_label(m[1]):
            return action, label(m[1]), explicit
    return None

def recall_response(field, value):
    if field.startswith(CUSTOM_PREFIX) and re.search(r"\b(?:i|my)\b", value, re.I):
        return f"You told me: {value}."
    return f"You told me your {display_field(field)} is {value}."

def match_field(requested, fields):
    """Exact aliases first, then a single close spelling match; no value matching."""
    requested = label(requested)
    exact = [f for f in fields if label(display_field(f)) == requested]
    if len(exact) == 1:
        return exact[0]
    if exact or len(requested) < 4:
        return None
    def score(candidate):
        if len(candidate) == len(requested):
            for i in range(len(requested)-1):
                if requested[:i] + requested[i:i+2][::-1] + requested[i+2:] == candidate:
                    return .97
        return SequenceMatcher(None, requested, candidate).ratio()
    scores = sorted(((score(label(display_field(f))), f)
                     for f in fields if abs(len(requested)-len(label(display_field(f)))) <= 2), reverse=True)
    if scores and scores[0][0] >= .88 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= .08):
        return scores[0][1]
    return None

def fallback_source(text):
    """Only explicit, single-statement first-person evidence may reach local Ollama."""
    if not isinstance(text, str) or not 5 <= len(text) <= 100 or not safe_custom_value(text):
        return None
    text = normalize(text).rstrip(".!")
    if not re.match(r"(?:(?:at|on|in|during|after|before|every) [\w -]{1,35} )?(?:i|my)\b", text, re.I) or re.search(r'[";]|\b(?:you|your|yours|please|tell|ask|send|write|save|remember)\b', text, re.I):
        return None
    return text

def model_entry(source, result):
    """No model-written facts: store only the literal source, under an evidenced topic."""
    source = fallback_source(source)
    if source is None or not isinstance(result, str) or len(result) > 400:
        return None
    try:
        obj = json.loads(result)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict) or set(obj) != {"topic", "evidence"}:
        return None
    topic, evidence = obj["topic"], obj["evidence"]
    if not isinstance(topic, str) or evidence != source or not valid_label(topic):
        return None
    if not re.search(r"(?<!\w)" + re.escape(normalize(topic)) + r"(?!\w)", source, re.I):
        return None
    return custom_field(topic), source
