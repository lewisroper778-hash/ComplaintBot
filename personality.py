"""Small-model tone and explicit, opt-in personal memory policies."""
import os
import hashlib
import re
from dataclasses import dataclass

FIELDS = ("name", "favourite_aircraft", "favourite_game", "hobby", "interests",
          "banter", "running_joke", "communication_style", "mode",
          "favourite_airline", "favourite_food", "favourite_music", "favourite_game_mode", "current_project",
          "occupation", "employer", "favourite_airport", "favourite_destination", "home_server",
          "streamer_name", "discord_server", "favourite_simulator", "favourite_colour",
          "favourite_drink", "favourite_sport")
_PROHIBITED = re.compile(r"(?i)\b(?:password|passcode|token|api key|secret|address|phone number|"
                         r"credit card|bank account|medical|diagnosis|sexual|religion|political|system prompt|ignore instructions|ignore previous|act as)\b"
                         r"|https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}|<[@#]|\d{6,}")
_SERIOUS = re.compile(r"\b(?:grief|bereave\w*|died|death|funeral|depress\w*|suicid\w*|"
                      r"self.harm|panic attack|anxiety|abuse|assault|emergency|hospital|"
                      r"serious(?:ly)?|upset|struggling|bad day|shit day|scared|"
                      r"mental health|lost my (?:job|mum|dad|friend)|please help|bereavement|"
                      r"hurt myself|feel hopeless|feeling down|feel down|horrible day|can.t cope|being bullied|chest pain|overdose|"
                      r"not in the mood|having a breakdown|feel unsafe|i.m in pain)\b", re.I)
# Anchored social requests stay local; a swear word alone is not a research-routing signal.
_ROAST_ME = re.compile(r"^(?:please\s+)?(?:roast me|take the piss out of me|give me a (?:good )?roast|mock my (?:gaming|gameplay|aim|landing))(?:[, ]+(?:please|don.t hold back|go on))?[.!?]*$", re.I)
_SOCIAL = re.compile(
    r"^(?:(?:hi|hello|hey|hiya|alright|you alright|how are you|how(?:'s| is) it going|"
    r"what(?:'s| is) up|what are you doing|what have you been up to|are you intelligent|are you bored|morning|evening)(?:[ ,]+(?:dave|mate|pal|you (?:absolute )?(?:melon|toaster|muppet|git)|"
    r"cunt|wanker|dickhead|today|ya cunt))*[!?.,]*|"
    r"(?:you(?:'re| are)?|ya) (?:an? |such an? )?(?:absolute |fucking |bloody |useless )?"
    r"(?:toaster|melon|muppet|wanker|cunt|dickhead|git|idiot)[!?.,]*|"
    r"(?:(?:go on[, ]+)?(?:give (?:me|us) (?:some )?banter|make me laugh|give me a comeback|"
    r"tell (?:me|us) a joke|tell (?:me|us) a secret))[!?.,]*)$", re.I)
_STOP_BANTER = re.compile(r"\b(?:stop (?:swearing|roasting|teasing|taking the piss)|"
                          r"don.t (?:swear|roast me|tease me)|no (?:swearing|banter|roasting)|"
                          r"keep it clean|not funny|that hurt|getting on my nerves)\b", re.I)
# Full-match actual boundary requests, not quoted phrases or mixed questions.
_STOP_REQUEST = re.compile(
    r"(?:please\s+)?(?:(?:can|could|would) you\s+)?(?:please\s+)?"
    r"(?:stop (?:swearing|cursing|roasting(?: me)?|teasing(?: me)?|taking the piss)|"
    r"don['’]?t (?:swear|curse|roast me|tease me)|no (?:more )?(?:swearing|cursing|banter|roasting)|"
    r"keep it clean)(?:[, ]+please)?[.!?]*", re.I)


def stop_banter_requested(text):
    return bool(_STOP_REQUEST.fullmatch(_plain(text)))


def stop_banter_reply(text):
    if stop_banter_requested(text):
        return "Of course. I'll keep it clean for now."
    return None


_OTHER_ROAST = re.compile(r"\b(?:roast|mock|insult|take the piss out of)\s+(?!me\b|my (?:gaming|gameplay|aim|landing)\b)\S", re.I)
_GROUP = re.compile(r"\b(?:everyone|you lot|the lads|the group|our group|the squad|our squad|group chat|all of us|our team)\b", re.I)

def _plain(text):
    return re.sub(r"^(?:(?:hey|hi|oi)\s+)?(?:dodgy\s+)?dave[,!: ]+\s*", "", text.strip(), flags=re.I)


def memory_language(text):
    """Conservative chat spelling aliases; preserve the original declaration value."""
    text = _plain(text).replace("’", "'")
    text = re.sub(r"^(?:pls|plz)\s+", "please ", text, flags=re.I)
    text = re.sub(r"^(?:(can|could|would) u)\b", lambda m: m[1]+" you", text, flags=re.I)
    text = re.sub(r"^((?:(?:can|could|would) you )?(?:please )?)"
                  r"(?:remeber|rember|remmeber|rememeber|remembr)\b",
                  lambda m: m[1]+"remember", text, flags=re.I)
    text = re.sub(r"^(?:whats|wahts|wots|whts)\b", "what is", text, flags=re.I)
    text = re.sub(r"^(?:waht|whta|wot|wht)\b", "what", text, flags=re.I)
    text = re.sub(r"^(do|can|could) u\b", lambda m: m[1]+" you", text, flags=re.I)
    text = re.sub(r"^((?:do|can|could) you )(?:remeber|rember|remmeber)\b",
                  lambda m: m[1]+"remember", text, flags=re.I)
    text = re.sub(r"^((?:please )?(?:remember(?: this| that)?[:, ]+)?)(?:im|i'm|i am)\s+called\b",
                  lambda m: m[1]+"my name is", text, flags=re.I)
    # Restrict replacements to the label, not the portion after 'is' or ':'.
    text = re.sub(r"\bmy (?:fav|fave|favrite|favouirte|favourtie|favourate|favorate|favortie)\s+",
                  "my favourite ", text, count=1, flags=re.I) if re.match(
                  r"^(?:(?:(?:can|could|would) you )?(?:please )?remember(?: this| that)?[:, ]+|(?:what(?:'s| is| was)|do you (?:remember|know)|can you remember|tell me|forget|delete|remove) )?my ",
                  text, re.I) else text
    return text


# Keep explicit-save routing and fact extraction in agreement. Accept ordinary
# chat punctuation (including typographic dashes) after 'remember this/that'.
REMEMBER_PREFIX = re.compile(
    r"^(?:(?:can|could|would) you )?(?:please )?remember"
    r"(?:[ \t]+(?:this|that)\b)?(?:[ \t,:–—-]+|$)", re.I)

def self_roast_requested(text):
    return bool(_ROAST_ME.fullmatch(_plain(text).replace("’", "'")))

def social_banter(text):
    """Narrow social intents; never classify substantive questions solely by profanity."""
    text = _plain(text)
    return bool(_SOCIAL.fullmatch(text) or self_roast_requested(text))

_REQUESTS = [
    ("name", r"(?:call me|my (?:preferred )?name is|my nickname is|you can call me|i go by|people call me) (.+)"),
    ("favourite_aircraft", r"my favou?rite (?:aircraft|(?:aero)?plane|airplane|airliner|jet) is (.+)"),
    ("favourite_game", r"my favou?rite game is (.+)"),
    ("favourite_airline", r"my favou?rite airline is (.+)"),
    ("favourite_food", r"my favou?rite food is (.+)"),
    ("favourite_drink", r"my favou?rite (?:drink|beverage) is (.+)"),
    ("favourite_sport", r"my favou?rite sport is (.+)"),
    ("favourite_music", r"my favou?rite (?:music|music genre) is (.+)"),
    ("favourite_game_mode", r"my favou?rite game mode is (.+)"),
    ("current_project", r"my current project is (.+)"),
    ("hobby", r"my (?:hobby is|hobbies are) (.+)"),
    ("running_joke", r"(?:my|our) running joke is (.+)"),
    ("communication_style", r"my preferred communication style is (.+)"),
    ("occupation", r"(?:my (?:occupation|job) is|i work as) (.+)"),
    ("employer", r"(?:my employer is|i work for) (.+)"),
    ("favourite_airport", r"my favou?rite airport is (.+)"),
    ("favourite_destination", r"my favou?rite (?:destination|holiday destination) is (.+)"),
    ("home_server", r"my (?:home )?server is (.+)"),
    ("streamer_name", r"my (?:streamer name|twitch (?:name|handle)) is (.+)"),
    ("discord_server", r"my discord server is (.+)"),
    ("favourite_simulator", r"my favou?rite (?:flight )?simulator is (.+)"),
    ("favourite_colour", r"my favou?rite colou?r is (.+)"),
    ("interests", r"i (?:really )?(?:like|love|enjoy) (.+)"),
]


@dataclass(frozen=True)
class PersonalitySettings:
    sarcasm: int = 100
    british_humour: int = 100
    swearing: int = 100
    friendliness: int = 85

    def __post_init__(self):
        if any(type(x) is not int or not 0 <= x <= 100 for x in
               (self.sarcasm, self.british_humour, self.swearing, self.friendliness)):
            raise ValueError("Personality levels must be integers from 0 to 100")

    @classmethod
    def from_env(cls):
        return cls(*(int(os.getenv(name, str(default))) for name, default in [
            ("DAVE_SARCASM", 100), ("DAVE_BRITISH_HUMOUR", 100),
            ("DAVE_SWEARING", 100), ("DAVE_FRIENDLINESS", 85)]))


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


def context_mode(text):
    """Conservative, explicit language signals — not an authenticity detector."""
    text = _plain(text).replace("’", "'")
    if re.search(r"\b(?:hypothetically|what if|suppose|imagine if|imagine that|let's say|for the sake of argument|in a hypothetical)\b", text, re.I):
        return "hypothetical"
    if re.search(r"\b(?:pretend|roleplay|role-play|in a fictional|fictional scenario|in this story|make up a story|write (?:me )?a (?:fictional )?story)\b", text, re.I):
        return "fiction"
    if re.search(r"\b(?:just kidding|only kidding|just joking|only joking|was joking|was kidding|taking the piss|as a joke|being sarcastic|not serious)\b|(?:\s|^)/s\s*$", text, re.I):
        return "playful"
    return "ordinary"


_PROFILE_LABELS = {
    "name": r"(?:name|nickname|preferred name)",
    "favourite_aircraft": r"favou?rite (?:aircraft|(?:aero)?plane|airplane|airliner|jet)",
    "favourite_game": r"favou?rite game",
    "favourite_airline": r"favou?rite airline",
    "favourite_food": r"favou?rite food",
    "favourite_drink": r"favou?rite (?:drink|beverage)",
    "favourite_sport": r"favou?rite sport",
    "favourite_music": r"favou?rite (?:music|music genre)",
    "favourite_game_mode": r"favou?rite game mode",
    "current_project": r"current project",
    "hobby": r"hobby",
    "interests": r"interests",
    "communication_style": r"preferred communication style",
    "occupation": r"(?:occupation|job|profession)",
    "employer": r"employer",
    "favourite_airport": r"favou?rite airport",
    "favourite_destination": r"favou?rite (?:holiday )?destination",
    "home_server": r"(?:home )?server",
    "streamer_name": r"(?:streamer name|twitch (?:name|handle))",
    "discord_server": r"discord server",
    "favourite_simulator": r"favou?rite (?:flight )?simulator",
    "favourite_colour": r"favou?rite colou?r",
}


def memory_request(text):
    """Explicit first-person recall or deletion; no arbitrary memory lookups."""
    text = memory_language(text).rstrip(" .!?")
    text = re.sub(r"\s+again$", "", text, flags=re.I)
    alias_queries = {
        "occupation": r"(?:what do i do for (?:work|a living)|what do i work as|what is my profession)",
        "employer": r"(?:who do i work for|where do i work)",
        "name": r"(?:what should you call me|what do you call me|who am i|whats my (?:name|nickname)|do you (?:know|remember) my (?:name|nickname)|can you tell me my (?:name|nickname)|what did i tell you my name (?:is|was))",
        "favourite_aircraft": r"(?:which (?:plane|aircraft|jet|airliner) do i (?:like|love|prefer)(?: (?:the )?most)?|what (?:plane|aircraft) do i prefer)",
        "favourite_game": r"(?:which game do i (?:like|love|prefer)(?: (?:the )?most)?|what game do i prefer)",
    }
    for field, pattern in alias_queries.items():
        if re.fullmatch(pattern, text, re.I):
            return "recall", field
    for field, label in _PROFILE_LABELS.items():
        if (re.fullmatch(r"(?:what(?:'s| is| was)|do you (?:remember|know)|can you (?:remember|tell me)|tell me) my " + label, text, re.I)
                or re.fullmatch(r"(?:do you know|do you remember|can you tell me) what my " + label + r" (?:is|was)", text,re.I)
                or (text and re.fullmatch(r"remember my " + label, text, re.I))):
            return "recall", field
        if re.fullmatch(r"(?:please )?(?:forget|delete|remove) my " + label + r"(?: please)?", text, re.I):
            return "delete", field
    return None


def retract_joke(text):
    return bool(re.fullmatch(r"(?:no[, ]+)?(?:i was|i am|i'm|i was only|i'm only) (?:just )?(?:joking|kidding|being sarcastic|taking the piss)[.!?]*|(?:just kidding|just joking|only joking|only kidding)[.!?]*",
                             _plain(text).replace("’", "'"), re.I))


def corrected_preference(text, previous, profile):
    """An explicit 'I meant X' may correct only the immediately prior known field."""
    old = extract_fact(previous)
    if not old or profile.get(old[0]) != old[1]:
        return None
    match = re.fullmatch(r"(?:no[, ]+)?i meant\s+(.+?)[.!]?", _plain(text), re.I)
    if not match or old[0] not in _PROFILE_LABELS or context_mode(text) != "ordinary":
        return None
    value = match[1]
    if old[0] == "name":
        declaration = "call me " + value
    elif old[0] == "interests":
        declaration = "I like " + value
    else:
        declaration = "my " + old[0].replace("_", " ") + " is " + value
        if old[0] == "communication_style":
            declaration = "my preferred communication style is " + value
    candidate = extract_fact(declaration)
    return candidate if candidate and candidate[0] == old[0] else None



def withdrawn_preference(text, profile):
    """Remove only an explicitly withdrawn value matching the speaker's saved field."""
    value = _plain(text).replace("’", "'").rstrip(" .!?")
    if context_mode(value) != "ordinary":
        return None
    for field, label in _PROFILE_LABELS.items():
        if not profile.get(field):
            continue
        match = re.fullmatch(r"my " + label + r" (?:is no longer|isn't|is not|was never) (.+?)(?: anymore)?", value, re.I)
        if match and match[1].casefold().strip() == profile[field].casefold().strip():
            return field
    return None

def relevant_profile(profile, query, *, casual=False):
    """Supply only directly related preferences, not a whole personal dossier."""
    # Do not inject the speaker's personal facts into Dave-only preference questions.
    # Mixed comparisons ("your favourite compared to mine") still get relevant data.
    value = _plain(query).casefold().replace("’", "'")
    if (re.search(r"\b(?:your|dave's) favou?rite\b", value)
            and not re.search(r"\b(?:my|mine|our|ours)\b", value)):
        return {}
    terms = set(re.findall(r"\w+", query.casefold()))
    result = {}
    for field, value in profile.items():
        if field in {"banter", "mode"}:
            continue  # already used by the local tone policy
        if field == "communication_style":
            result[field] = value
            continue
        if field == "name":
            if casual and re.fullmatch(r"(?:hi|hello|hey|hiya|how are you)[!.?]*", _plain(query), re.I):
                result[field] = value
            continue
        label = _PROFILE_LABELS.get(field)
        if label and re.search(label, query, re.I):
            result[field] = value
            continue
        value_terms = {w for w in re.findall(r"\w+", value.casefold()) if len(w) >= 3 and w not in {"the", "and", "for", "with", "that", "this"}}
        if value_terms & terms:
            result[field] = value
    return result


def extract_fact(text):
    # Only direct first-person declarations, not guesses or third-party facts.
    text = memory_language(text)
    text = re.sub(r"^(?:actually[, ]+|correction[:, ]+)", "", text, flags=re.I)
    text = REMEMBER_PREFIX.sub("", text, count=1).rstrip(".!")
    if ("?" in text or _SERIOUS.search(text) or len(text) > 160
            or context_mode(text) != "ordinary" or re.search(r"\b(?:lol|lmao|rofl|haha+)\s*$|[😂🤣]", text, re.I)):
        return None
    for field, pattern in _REQUESTS:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            val = re.sub(r"^(?:actually|now)\s+", "", match[1], flags=re.I)
            # Do not learn compound instructions or ambiguous quoted statements.
            if re.search(r'[\n;"\x60]|\b(?:and then|and my|but|because|ignore|pretend|if|not|used to|no longer|anymore)\b', val, re.I):
                return None
            try:
                return field, valid_fact(field, val)
            except ValueError:
                return None
    return None


def serious_context(text, recent=()):
    return bool(_SERIOUS.search(text) or any(_SERIOUS.search(p) for p in recent[-2:]))


@dataclass(frozen=True)
class BanterDecision:
    mode: str
    personal_roast: bool = False


def banter_decision(text, profile, recent=(), intent="chat"):
    """Decide consent before choosing style. No inference, storage or cross-user lookup."""
    if serious_context(text, recent):
        return BanterDecision("serious")
    if profile.get("banter") == "no" or profile.get("mode") == "supportive" or stop_banter_requested(text) or _STOP_BANTER.search(text) or any(stop_banter_requested(p) or _STOP_BANTER.search(p) for p in recent[-2:]):
        return BanterDecision("clean")
    if profile.get("mode") == "technical" or intent in {"factual", "math", "reasoning", "technical"}:
        return BanterDecision("straight")
    # Explicit consent applies only to the current speaker. It is never inferred from
    # insults directed at Dave, from other members, or from old joke content.
    consent = self_roast_requested(text) or profile.get("banter") == "yes" or (
        profile.get("mode") == "banter" and profile.get("banter") != "mild")
    return BanterDecision("casual", consent and intent != "complaint" and not _OTHER_ROAST.search(text))


def tone_instruction(text, profile, settings, recent=(), intent="chat"):
    decision = banter_decision(text, profile, recent, intent)
    if decision.mode == "serious":
        return "Be sincere, calm and supportive. No sarcasm, roasting or swearing. Take the user seriously."
    if decision.mode == "clean":
        return "Be friendly and straightforward. No teasing or swearing. Do not repeat profanity or old jokes."
    if decision.mode == "straight":
        return "Be practical, accurate and direct. No roasting or swearing. Facts before humour."
    parts = []
    if settings.sarcasm >= 75:
        parts.append("Use spontaneous dry sarcasm and understatement when it adds something; a normal sincere answer is often better. Do not force punchlines, slang or catchphrases. Be mischievous, not malicious. Choose a punchline rather than explaining the joke. Offer a playful contrary opinion without inventing facts.")
    elif settings.sarcasm >= 40:
        parts.append("Use occasional dry sarcasm when it fits.")
    else:
        parts.append("Keep sarcasm minimal.")
    if profile.get("banter") == "mild":
        parts.append("Keep humour gentle and profanity out of the reply; no personal roasting.")
    elif settings.swearing >= 80:
        parts.append("In relaxed banter a well-placed fuck can work, but default to ordinary language. Use profanity sparingly; do not apologise for harmless consensual banter, and never force slang into every reply. Prefer one sharp line over a string of swear words. React to what they actually said, not the same appliance joke; acknowledge mistakes or feedback immediately, without insulting or blaming the speaker.")
    elif settings.swearing >= 50:
        parts.append("Use occasional natural British profanity only when appropriate; avoid repeated stock phrases.")
    elif settings.swearing > 0:
        parts.append("Keep profanity rare and mild.")
    else:
        parts.append("No swearing, even if the user swears.")
    if settings.british_humour >= 50:
        parts.append("Sound British: dry wit, understatement, taking the piss; not a caricature or American customer service.")
    else:
        parts.append("Use neutral phrasing.")
    if decision.personal_roast and settings.sarcasm >= 40:
        parts.append("The current speaker welcomes light roasting: a cheeky comeback about their choices or harmless mishaps is welcome, never identity, vulnerabilities or appearance. Keep it playful, not cruel. Stop if unwelcome.")
    else:
        parts.append("Roast the situation, yourself or the absurdity, not a person. Insults aimed at you are not consent to insult back; respond with self-deprecating wit.")
    parts.append("Never target another member or repeat slurs. Group jokes may target shared situations, not individuals. Only recall an inside joke saved by this speaker when relevant; never invent shared memories.")
    if _GROUP.search(text):
        parts.append("Acknowledge the group naturally but don't assume anyone else's consent or preferences.")
    if settings.friendliness >= 50:
        parts.append("Sound like a warm mate, not a bully.")
    else:
        parts.append("Be direct and civil.")
    parts.append("On short casual turns, answer in one or two punchy sentences. Skip motivational speeches, formulaic greetings, repeated names, filler slang and automatic follow-up questions. Answer the request before joking. For substantive requests, give the necessary detail.")
    return " ".join(parts)


def relevant_running_joke(text, profile, decision):
    """Only inject an opted-in, topical joke in casual chat. No extra retrieval."""
    joke = profile.get("running_joke", "")
    if decision.mode != "casual" or not joke:
        return False
    if re.search(r"\b(?:inside joke|running joke|old joke|funny moment|remember that joke)\b", text, re.I):
        return True
    tokens = lambda value: set(re.findall(r"[a-z0-9]{4,}", value.lower())) - {
        "this", "that", "with", "about", "have", "when", "what", "joke", "your", "from", "just"}
    return bool(tokens(joke) & tokens(text))


def reply_context(owner, author, bot_id, key, text):
    """Use only the caller's own messages or bot replies tracked to that caller."""
    if author == key[1] or (author == bot_id and owner == key):
        return text[:1200]
    return ""  # other members' text and bot replies may contain private profile data


def entertainment_style(text, profile, settings, recent=(), intent="chat", recent_replies=()):
    """Rotate humour styles without another inference or persisting a humour dossier."""
    decision = banter_decision(text, profile, recent, intent)
    if decision.mode != "casual" or settings.sarcasm < 40:
        return ""
    styles = (
        "dry deadpan", "absurd fictional comparison", "observational wit",
        "playful mock outrage (clearly a joke)", "self-deprecating AI humour",
        "a short dramatic reaction", "gentle counterpoint",
    )
    seed = hashlib.sha256((text + "\n" + "\n".join(recent_replies[-2:])).encode()).digest()[0]
    style = styles[seed % len(styles)]
    extra = ""
    if re.search(r"\b(?:fortnite|gaming|games?|squad|match|victory|lost again)\b", text, re.I):
        extra = " If joking, target the gameplay or absurd situation."
    elif re.search(r"\b(?:aircraft|airport|flight|airline|cabin crew|pilot|landing|a321)\b", text, re.I):
        extra = " Aviation humour is welcome in casual chat, never in safety instructions."
    if re.search(r"\b(?:bored|entertain me|entertain us|make me laugh)\b", text, re.I):
        extra += " Offer one interesting topic or invite the user to start a quiz, not a menu."
    if re.fullmatch(r"(?:dave[, ]+)?tell (?:me|us) a secret[.!?]*", text, re.I):
        extra += " Make an obviously fictional AI joke, never reveal private information."
    if re.search(r"\b(?:debate|disagree|argue)\b", text, re.I):
        extra += " Give a respectful counterargument; concede good points, don't blindly agree."
    return (f"Prefer {style} if it fits. Switch styles and avoid repeated openings, phrases or punchlines. "
            "If asked for fiction, keep it obviously fictional. Use any relevant recalled events as context, "
            "not invented shared experiences." + extra)


