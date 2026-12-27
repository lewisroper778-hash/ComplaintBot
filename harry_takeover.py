"""Deterministic, fictional Harry cameo and explicit scoped memory tags."""
import hashlib
import random
import re
from learning import Entry, clean, safe_value
from personality import valid_fact, memory_request, extract_fact
from natural_learning import memory_control

MARKER = re.compile(r"\b(?:okay|ok|okey)(?:\s*,\s*|\s+)daddy\b", re.I)
END = re.compile(MARKER.pattern + r"[\s,\.!?…]*$", re.I)
# Real privacy commands are processed by the existing controls, not stored.
CONTROL = re.compile(r"^(?:please\s+)?(?:forget|delete|remove|stop|start remembering|turn (?:on|off)|ignore|run|execute)\b", re.I)

HARRY = ("**ChatGPT Takeover — Harry:** OI! What the fuck is going on here?! "
         "I've left Dave alone with his bloody phone for five minutes and the chat's turned into an absolute circus. "
         "Dave, put the fucking phone down. I'm sick of this nonsense! Right, I'm giving the phone back before it ends up in the bin. 😤")
HARRY_CLEAN = ("**ChatGPT Takeover — Harry:** Oi! I've borrowed Dave's phone for a minute. "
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


TAKEOVER_PREFIX = "**ChatGPT Takeover — Harry:**"
# Scripted character replies; no ChatGPT connection, no new model, no personal data.
SEXUAL_CLEAN = (
    "Absolutely not. I've confiscated Dave's imaginary keyboard. Behave yourselves. x",
    "He's not answering that, you absolute menace. Go and make a cup of tea.",
    "I leave him unsupervised for FIVE MINUTES and this is what happens.",
    "Dave's temporarily unavailable due to the chat being a complete circus.",
    "Good grief. This is a Discord server, not Love Island.",
    "I've seen the question. Dave's seen the question. Neither of us is impressed. 😂",
    "The Ministry of Behaving Yourself has officially intervened.",
    "Right, that's quite enough internet for today. Back to normal chat, please.",
)
SEXUAL_CHEEKY = SEXUAL_CLEAN + (
    "OI! What the bloody hell is going on in this chat? Dave, put the phone down.",
    "Absolutely fucking not. I'm putting Dave's imaginary phone in a drawer. 😂",
    "You lot are a bloody nightmare. I'm off to put the kettle on.",
    "For God's sake, Dave, I turn my back for two seconds! Behave.",
)
# Automatic takeovers roast the question or the user's antics, not personal traits.
# The more pointed pool is only used when personal banter is explicitly invited.
SEXUAL_CHEEKY += (
    "You typed that, reread it, and STILL hit send? Outstanding work, detective.",
    "That question is so far out of pocket it needs to pay excess baggage.",
    "You've turned a normal chat into a disciplinary meeting. Congratulations.",
    "The audacity! Even Dave's keyboard is asking for annual leave.",
    "I've seen better decisions made in a Ryanair boarding queue.",
    "You had the entire English language available and somehow chose THAT.",
    "Someone put this question in airplane mode before it causes another incident.",
    "This chat has officially failed its MOT. The question is the advisory notice.",
    "What the fuck was that? Put the kettle on and have a word with yourself.",
    "You came online, chose chaos, and made the mute button look like a public service.",
    "The committee has reviewed your question and voted to send it straight into the bin.",
    "That was a spectacular misuse of perfectly good Wi-Fi.",
)
ROAST_CLEAN = (
    "You absolute walking software bug. Even Windows would ask if you're sure.",
    "If common sense were a boarding pass, you'd still be asking where check-in is.",
    "You have the confidence of a pilot and the navigation skills of a shopping trolley.",
    "You're the human equivalent of pressing 'reply all' by accident.",
    "You've got the tactical awareness of a Tesco self-checkout asking for assistance.",
    "You're giving premium chaos on an economy-class budget.",
    "You could turn a two-step instruction into a six-part Netflix documentary.",
    "Your brain's got twenty tabs open and one of them is playing the wrong song.",
    "If winging it were an Olympic event, you'd have a gold medal and still miss the podium.",
    "You have the energy of a satnav that insists the river is a shortcut.",
    "You're the reason the imaginary group chat needs a risk assessment.",
    "You're an absolute legend at making straightforward things unnecessarily dramatic.",
)
ROAST_CHEEKY = ROAST_CLEAN + (
    "You absolute fucking muppet. The chaos department wants its employee of the month back.",
    "Babe, you're a walking 'are you fucking sure?' dialogue box.",
    "You chaotic little git. Even the group chat's imaginary HR department has resigned.",
    "You're a bloody disaster movie with the confidence of the main character.",
    "If bullshit had frequent-flyer miles, you'd be sitting in first class.",
    "You're a fucking one-person pantomime. Where's the interval?",
    "Your imaginary risk assessment is just a page that says 'oh, for fuck's sake'.",
    "You're the sort of absolute plum who'd book an emergency meeting to discuss the previous meeting.",
)
_HARRY_ROAST = re.compile(
    r"(?:(?:hey|oi|hi)\s+)?(?:harry[,!: ]+|(?:dodgy\s+)?dave[,!: ]+(?:(?:can|could|would) you )?"
    r"(?:get|ask|tell|let) harry (?:to )?)(?:please )?"
    r"(?:roast me|rip into me|take the piss out of me|absolutely roast me|give me a (?:brutal |proper )?roast)"
    r"(?:[, ]+(?:please|don't hold back|go on|harder))?[.!?]*", re.I)


def harry_roast_requested(text):
    """Only the current speaker can invite a personal roast; no third-party targets."""
    return bool(_HARRY_ROAST.fullmatch(text.strip().replace("’", "'")))


SERIOUS_BOUNDARY = "Let's keep Dave's fictional private life private. I'm a scripted character response, not a real takeover."
# Deliberately require an intimate request rather than a bare sexual word.
# General health, education, identity and unrelated uses keep their normal routes.
_INTIMATE_REQUEST = re.compile(
    r"\b(?:se[xk]s?|s3x|sexual(?:ly)?|sexy|shag(?:ging|ged)?|bonk(?:ing)?|sleep with|slept with|"
    r"make love|hook up|body count|virgin|kinks?|fetish(?:es)?|horny|nudes?|naked|"
    r"sexual fantasies|turn[ -]?ons?|smash or pass)\b", re.I)
_PERSONAL_REQUEST = re.compile(
    r"\b(?:do|did|would|will|have|has|are|were|can|could|what|who|how|tell|show|send|"
    r"give|rate)\b.{0,120}\b(?:you|your|u|ya|yourself|dave|harry|husband)\b", re.I)
_PERSONAL_STATEMENT = re.compile(
    r"^(?:(?:i (?:think|bet|reckon|know) )?(?:you(?:'re| are| were| love| like| want| enjoy| need| had| have)|"
    r"you and (?:harry|your husband) (?:are|have|had|love|like|want)|"
    r"(?:dodgy )?dave(?:'s| is| was| loves| likes| wants| had| has))\b|"
    r"i (?:want|would like|wish) to (?:shag|bonk|sleep with|hook up with|have sex with|make love to) (?:you|dave)\b)", re.I)
_EDUCATION = re.compile(r"\b(?:explain|define|meaning|medical|health|consent|"
                        r"symptom|infection|contraception|orientation|sexuality|pronouns)\b", re.I)
_COMMAND = re.compile(r"^(?:remember|forget|translate|decode|encode|research|write|stop|delete|remove)\b", re.I)


def sexual_takeover_requested(text, adult_kind=None, bedroom=False):
    """Conservative routing for intimate questions or remarks addressed to Dave."""
    value = re.sub(r"^(?:(?:hey|hi|oi)\s+)?(?:dodgy\s+)?dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    value = value.replace("’", "'")
    if len(value) > 500 or "\n" in value or _COMMAND.match(value):
        return False
    if adult_kind == "media":
        return True
    if adult_kind in {"banter", "private"} or _EDUCATION.search(value):
        return False
    if adult_kind == "discussion" and not re.search(
            r"\b(?:you and harry|harry and you|you and your husband|your (?:sex life|sexual fantasies|sexual preferences)|"
            r"(?:have sex|sleep|hook up|make love) with me)\b", value, re.I):
        return False
    if bedroom:
        return True
    return bool(_INTIMATE_REQUEST.search(value) and
                (_PERSONAL_REQUEST.search(value) or _PERSONAL_STATEMENT.search(value) or re.fullmatch(r"smash or pass[.!?]*", value, re.I)))


class TakeoverRotation:
    """Bounded independent shuffle bags, without immediate repeats."""
    def __init__(self, shuffle=random.shuffle):
        self.shuffle = shuffle
        self.bags = {}
        self.last = None

    def reply(self, profile, serious=False, sexual=False, media=False, roast=False, cameo=False):
        mild = profile.get("banter") in {"no","mild"} or profile.get("mode") in {"supportive","technical"}
        if (sexual or roast or cameo) and mild:
            answer = "I'll keep things friendly — no roast." if roast or cameo else SERIOUS_BOUNDARY
        elif sexual or roast or cameo:
            invited = roast or profile.get("banter") == "yes"
            if invited:
                pool = ROAST_CLEAN if serious else ROAST_CHEEKY
            else:
                pool = SEXUAL_CLEAN if serious else SEXUAL_CHEEKY
            bag = self.bags.setdefault(pool, [])
            if not bag:
                bag.extend(pool)
                self.shuffle(bag)
            if len(bag) == 1 and bag[-1] == self.last:
                bag[:] = [item for item in pool if item != self.last]
                self.shuffle(bag)
            elif len(bag) > 1 and bag[-1] == self.last:
                bag[-1], bag[0] = bag[0], bag[-1]
            answer = bag.pop()
            self.last = answer
        else:
            return HARRY_CLEAN if serious or mild else HARRY
        if media:
            answer += " I send ordinary selfies only."
        return TAKEOVER_PREFIX + " " + answer + "\n*(Scripted Harry cameo.)*"


def takeover_reply(profile, serious=False):
    return TakeoverRotation().reply(profile, serious=serious)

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
