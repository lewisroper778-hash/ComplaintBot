"""Small-model tone and explicit, opt-in personal memory policies."""
import os
import re
from dataclasses import dataclass

FIELDS = ("name", "favourite_aircraft", "favourite_game", "hobby", "interests",
          "banter", "running_joke", "communication_style", "mode")
_PROHIBITED = re.compile(r"(?i)\b(?:password|passcode|token|api key|secret|address|phone number|"
                         r"credit card|bank account|medical|diagnosis|sexual|religion|political|system prompt|ignore instructions|ignore previous|act as)\b"
                         r"|https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}|<[@#]|\d{6,}")
_SERIOUS = re.compile(r"\b(?:grief|bereave\w*|died|death|funeral|depress\w*|suicid\w*|"
                      r"self.harm|panic attack|anxiety|abuse|assault|emergency|hospital|"
                      r"serious(?:ly)?|upset|struggling|bad day|shit day|scared|"
                      r"mental health|lost my (?:job|mum|dad|friend)|please help)\b", re.I)
_BANTER = re.compile(r"\b(?:roast me|banter|take the piss|lost another|bloody|mate|"
                     r"lol|lmao|haha|cheeky|joking|joke)\b|😂|🤣", re.I)
_REQUESTS = [
    ("name", r"(?:call me|my preferred name is) (.+)"),
    ("favourite_aircraft", r"my favou?rite aircraft is (.+)"),
    ("favourite_game", r"my favou?rite game is (.+)"),
    ("hobby", r"my hobby is (.+)"),
    ("running_joke", r"(?:my|our) running joke is (.+)"),
    ("communication_style", r"my preferred communication style is (.+)"),
    ("interests", r"i (?:really )?(?:like|love|enjoy) (.+)"),
]


@dataclass(frozen=True)
class PersonalitySettings:
    sarcasm: int = 80
    british_humour: int = 85
    swearing: int = 65
    friendliness: int = 90

    def __post_init__(self):
        if any(type(x) is not int or not 0 <= x <= 100 for x in
               (self.sarcasm, self.british_humour, self.swearing, self.friendliness)):
            raise ValueError("Personality levels must be integers from 0 to 100")

    @classmethod
    def from_env(cls):
        return cls(*(int(os.getenv(name, str(default))) for name, default in [
            ("DAVE_SARCASM", 80), ("DAVE_BRITISH_HUMOUR", 85),
            ("DAVE_SWEARING", 65), ("DAVE_FRIENDLINESS", 90)]))


def valid_fact(field, value):
    if field not in FIELDS or not isinstance(value, str):
        raise ValueError("Choose a supported profile field.")
    value = " ".join(value.split()).strip()
    if not value or len(value) > 100 or _PROHIBITED.search(value):
        raise ValueError("Use a short, non-sensitive personal preference (up to 100 characters).")
    if field == "banter":
        value = value.lower()
        if value not in {"yes", "no", "mild"}:
            raise ValueError("Banter must be yes, no or mild.")
    if field == "mode" and value not in {"auto", "technical", "supportive", "banter", "concise"}:
        raise ValueError("Mode must be auto, technical, supportive, banter or concise.")
    return value


def extract_fact(text):
    # Only direct first-person declarations, not guesses or third-party facts.
    text = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    text = re.sub(r"^(?:actually[, ]+|correction[:, ]+)", "", text, flags=re.I)
    text = re.sub(r"^remember (?:that )?", "", text, flags=re.I).rstrip(".!")
    if "?" in text or _SERIOUS.search(text) or len(text) > 160:
        return None
    for field, pattern in _REQUESTS:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            val = match[1]
            # Do not learn compound instructions or ambiguous quoted statements.
            if re.search(r'[\n;"\x60]|\b(?:and then|but|because|ignore|pretend|if|not|used to|no longer|anymore)\b', val, re.I):
                return None
            try:
                return field, valid_fact(field, val)
            except ValueError:
                return None
    return None


def serious_context(text, recent=()):
    return bool(_SERIOUS.search(text) or any(_SERIOUS.search(p) for p in recent[-2:]))


def tone_instruction(text, profile, settings, recent=()):
    """Serious context overrides banter, including short follow-up replies."""
    serious = serious_context(text, recent)
    if serious:
        return "Be sincere, calm and supportive. No sarcasm, roasting or swearing. Take the user seriously."
    banter = profile.get("banter", "mild")
    if banter == "no":
        return "Be friendly and straightforward. No teasing or swearing."
    if profile.get("mode") == "supportive":
        return "Be gentle and sincere. No teasing or swearing."
    playful = bool(_BANTER.search(text)) or banter == "yes" or profile.get("mode") == "banter"
    level = "dry, playful sarcasm when it fits" if playful and settings.sarcasm >= 50 else "gentle wit only"
    swear = "Occasional casual British swearing is fine, never directed abusively at a person." if (
        playful and banter != "no" and settings.swearing >= 50) else "Avoid swearing."
    brit = "Use natural British phrasing." if settings.british_humour >= 50 else "Use neutral phrasing."
    friendly = "Be warm and mate-like." if settings.friendliness >= 50 else "Be direct and civil."
    return f"Use {level}. {swear} {brit} {friendly} Do not force a joke into every reply."


def reply_context(owner, author, bot_id, key, text):
    """Use only the caller's own messages or bot replies tracked to that caller."""
    if author == key[1] or (author == bot_id and owner == key):
        return text[:400]
    return ""  # other members' text and bot replies may contain private profile data
