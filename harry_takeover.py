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


ADAM_SIGNOFFS = (
    "Okay, Daddy.", "UwU ✨", "As you wish, Your Majesty.", "Slay, Captain.",
    "Yass queen! 👑", "Certified yapper approved.", "Ten-four, princess.",
    "Love that journey for you.", "Okey dokey, drama llama.", "Meow, respectfully.",
    "Your royal nonsense has been processed.", "Consider yourself officially bamboozled.",
    "Roger that, chaos coordinator.", "Serving facts and absolutely no dignity.",
    "You're welcome, Your Royal Highness.", "Pookie protocol activated.",
    "And that's on periodt.", "Signed, sealed, and mildly unhinged.",
    "Wink wonk 😉", "Beep boop, bestie.", "Sincerely, the Ministry of Sass.",
    "Go forth and be iconic.", "The council of nonsense approves.",
    "That's showbiz, babes.", "Mic drop. 🎤", "The drama is complimentary.",
    "Over and out, superstar.", "Aww, bless your cotton socks.",
    "Dave has left the building (emotionally).", "Absolutely scandalous. 💅",
    "Your wish is my questionable command.", "Ta-ra, troublemaker!",
)

TOM_SIGNOFFS = (
    "Alright, handsome 😉", "Careful, charm levels are off the charts.",
    "That's a cheeky wink from Dave. 😉", "Behave yourself, you charmer.",
    "Ten out of ten for the banter, gorgeous.", "A little wink for good measure. 😉",
    "Someone get the flirting department a cup of tea.", "You absolute charmer.",
    "Smooth as a freshly polished runway. 😉", "Flirt level: cleared for take-off.",
    "Well, hello, trouble. 😉", "Save some charisma for the rest of us.",
    "That was positively charming.", "Dave's fictional wink has entered the chat.",
    "A touch of charm, a whole lot of nonsense. 😉", "Someone call the charisma police.",
)

def tom_target(author, configured_id="", username="thomaswilk"):
    return adam_target(author, configured_id, username)

def invited_flirting(text):
    value = re.sub(r"^(?:(?:hey|hi|oi)\s+)?(?:dodgy\s+)?dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    return bool(re.fullmatch(
        r"(?:please\s+)?(?:(?:can|could|would) you )?(?:flirt with me|chat me up|give me (?:a )?(?:cheeky |flirty )?(?:pick[- ]?up line|compliment))(?: please)?[.!?]*",
        value,re.I))

def append_signoff(text, suffix):
    """One separate line per ordinary reply; never modify code, data or URLs."""
    if not text.strip() or re.search(r"https?://|^\s*(?:Sources:|\[\d+\]|\|)|`",text,re.I|re.M):
        return text
    if any(text.rstrip().endswith(s) for s in ADAM_SIGNOFFS + TOM_SIGNOFFS):
        return text
    return text.rstrip() + "\n\n" + suffix

def adam_signoff(text, suffix=ADAM_SIGNOFFS[0]):
    return append_signoff(text,suffix)

class SignoffRotation:
    """Separate fixed cycles; opt-out before decoration, no sensitive storage."""
    def __init__(self):
        self.indices = {"adam": 0, "tom": 0}
        self.blocked = set()

    def set_blocked(self, who, blocked):
        if blocked:
            self.blocked.add(who)
        else:
            self.blocked.discard(who)

    def decorate(self, who, text):
        if who in self.blocked:
            return text
        pool = ADAM_SIGNOFFS if who == "adam" else TOM_SIGNOFFS
        index = self.indices[who]
        result = append_signoff(text,pool[index])
        if result != text:
            self.indices[who] = (index + 1) % len(pool)
        return result
