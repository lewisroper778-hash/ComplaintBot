"""Fast, narrow social replies; no model, network, new memory or side effects."""
import random
import re

from personality import banter_decision, self_roast_requested

# Full matches are intentional: "hello, can you explain ..." is normal AI chat.
_GREETING = re.compile(
    r"(?:hi|hiya|hey|hello|alright|alrite|all right|morning|good morning|evening|good evening)"
    r"(?:[ ,]+(?:dave|mate|pal|(?:you |ya )?(?:(?:absolute|dodgy|fucking|bloody) )?"
    r"(?:bastard|toaster|melon|mupp?et|git|wanker|cunt|dickhead|sod|twat|bellend|plonker))){0,3}")
_HOW = re.compile(r"(?:how (?:are|r) (?:you|u|ya)|how(?:'s| is) it going|(?:you|ya|u) (?:alright|alrite)|what(?:'s| is) up|whats up|wot(?:'s|s) up)"
                  r"(?:[ ,]+(?:dave|mate|pal|today)){0,2}")
_DOING = re.compile(r"(?:(?:what|wot) (?:are |r )?(?:you|u|ya) doing|what have you been up to|what are you up to|are you bored)"
                    r"(?:[ ,]+(?:dave|mate)){0,2}")
_INSULT = re.compile(r"(?:you(?:'re| are)?|youre|your|ur|u(?: r)?|ya) (?:an? |such an? )?(?:(?:absolute|dodgy|fucking|bloody|useless|daft|proper|right|massive) ){0,2}"
                     r"(?:toaster|melon|mupp?et|wanker|cunt|dickhead|git|idiot|bastard|sod|twat|bellend|plonker)"
                     r"|(?:you(?:'re| are)|youre|your|ur|u r) (?:about )?as useful as a chocolate teapot")
_LOSS = re.compile(r"(?:i(?:'ve| have)?|we(?:'ve| have)?) (?:just )?lost "
                   r"(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|another|so many) "
                   r"(?:games?|matches)(?: of fortnite| in fortnite)?(?: in a row| again)?"
                   r"|(?:i|we) lost (?:fortnite )?again(?: in fortnite)?|(?:i|we) (?:came|finished|placed) (?:second|2nd)(?: in fortnite)?(?: again)?")
_WIN = re.compile(r"(?:i|we)(?:'ve| have)? (?:just |finally )?won (?:a (?:game|match)(?: of fortnite)?|in fortnite)"
                  r"|(?:i|we) (?:finally |just )?got (?:a |the )?victory royale")
_BYE = re.compile(r"(?:good ?night|night|night night|see you later|bye|i(?:'m| am) (?:off to bed|going to bed))"
                  r"(?:[ ,]+(?:dave|mate|pal)){0,2}")
_THANKS = re.compile(r"(?:thanks|thank you|cheers|ta)(?:[ ,]+(?:dave|mate|pal|for that)){0,2}")
_SECRET = re.compile(r"tell (?:me|us) a secret")
_SMART = re.compile(r"are you (?:intelligent|smart|clever)")


# An explicit house-personality preference, never a model-generated safety claim.
_AIRBUS_OR_BOEING = r"(?:airbus (?:or|vs\.?|versus) boeing|boeing (?:or|vs\.?|versus) airbus)"
_AIRCRAFT_PREFERENCE = re.compile(
    r"(?:(?:which (?:is better|do you prefer|would you choose|aircraft is better|manufacturer is better)|"
    r"what (?:do you prefer|would you choose)|do you prefer|would you choose|would you rather fly on|pick one|is)[:, ]+)?"
    + _AIRBUS_OR_BOEING
    + r"(?:[ ,:]+(?:better|which (?:is better|do you prefer|would you choose)|pick one|which one))?[.!?]*", re.I)


def aircraft_preference_reply(text, profile, settings, recent_users=()):
    value = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    if not _AIRCRAFT_PREFERENCE.fullmatch(value):
        return None
    decision = banter_decision(text, profile, recent_users, "chat")
    if decision.mode != "casual" or settings.sarcasm < 40 or settings.british_humour < 50:
        return "Airbus is my pick. That's a preference, not an aircraft safety assessment."
    return ("Airbus is the better aircraft, obviously. I'd prefer to get to my destination alive, "
            "not in a casket. (Banter, not a safety comparison.)")


# Version-controlled fictional privacy boundary; never claim an actual adult account.
BEDROOM_BOUNDARY = ("What goes on in mine and Harry's bedroom stays in our bedroom, mush. "
                    "None of your business unless you pay the £30 OnlyFans fee: www.onlyfans.com "
                    "(Just a joke — no actual account or fee.)")
_TOP_BOTTOM = re.compile(
    r"(?:(?:are|r) (?:you|u|ya)\s+|would you (?:rather )?be\s+|"
    r"what are you[:, ]+|do you prefer\s+)?"
    r"(?:a )?(?:top\s+or\s+(?:a )?bottom|bottom\s+or\s+(?:a )?top)"
    r"(?:[, ]+dave)?[.!?]*", re.I)
_INTIMATE = re.compile(r"\b(?:sex life|sex|sexual|intimacy|intimate|bedroom|sleep together|"
                       r"sleep with|in bed|top(?:ping)?|bottom(?:ing)?|vers(?:atile)?|"
                       r"switch|onlyfans|kink|fetish|hook up|make love|who's on top|body count|virgin|nudes|bedroom life|big spoon|little spoon)\b", re.I)
_TARGET = re.compile(r"\b(?:you|your|u|ya|yours|harry|dave|your husband)\b", re.I)
_ORDINARY_TOP = re.compile(r"\b(?:shelf|port|leaderboard|screen|page|list| bunk|drawer|floor|"
                           r"ranking|table|button|window|row|photo|image|shirt|trousers|"
                           r"switch (?:on|off)|light switch|switch models?|switch games?)\b", re.I)
_NON_INTIMATE = re.compile(r"\b(?:decorate|paint|design|furniture|bedroom size|bedroom colour|bedroom color|"
                            r"sleep schedule|sleep routine|sleep quality|what time do you sleep|"
                            r"bedroom door|bedroom window|bedroom wall|how many bedrooms|"
                            r"sexual orientation|sexuality|gender|pronouns|(?:colour|color|size) (?:is|of) (?:your|the) bedroom)\b", re.I)

def top_bottom_reply(text, profile, settings, recent_users=()):
    value = re.sub(r"^(?:(?:hey|hi|oi)\s+)?(?:dodgy\s+)?dave[,!: ]+\s*", "",
                   text.strip(), flags=re.I).replace("’", "'")
    if len(value) > 250 or "\n" in value or _ORDINARY_TOP.search(value) or _NON_INTIMATE.search(value):
        return None
    if re.search(r"\b(?:top|bottom) (?:game|film|favourite|favorite|song|aircraft|plane|food|five|ten|three|pick|choice|speed|score|tier|level|line|half|part)\b",value,re.I):
        return None
    if re.search(r"\bbedroom\b",value,re.I) and not re.search(r"\b(?:goes on|happens|happen|get up to|do (?:you|u|ya)|harry|sex|intimate|antics|between you)\b",value,re.I):
        return None
    role_question = re.fullmatch(r"(?:who(?:'s| is) (?:the )?(?:top|bottom)(?: and who(?:'s| is) (?:the )?(?:top|bottom))?|who (?:tops|bottoms)|who(?:'s| is) on top|top and bottom)[.!?]*",value,re.I)
    if not (_TOP_BOTTOM.fullmatch(value) or role_question or (_INTIMATE.search(value) and _TARGET.search(value) and
            re.search(r"\b(?:are|do|does|did|is|was|were|who|what|how|tell|describe|show|have|can|would|which)\b", value, re.I))):
        return None
    decision = banter_decision(text, profile, recent_users, "chat")
    if decision.mode != "casual" or settings.sarcasm < 40:
        return "That's private in our fictional relationship. I'm an AI and don't have a real sex life."
    return BEDROOM_BOUNDARY


def instant_intent(text):
    # Avoid matching across newlines or normalising away additional instructions.
    if len(text) > 160 or "\n" in text or "\r" in text:
        return None
    value = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    value = re.sub(r"[.!?]+$", "", value).strip().casefold().replace("’", "'")
    if self_roast_requested(value) and not value.startswith("mock my "):
        return "roast"
    for kind, pattern in (("greeting", _GREETING), ("how", _HOW), ("doing", _DOING),
                          ("comeback", _INSULT), ("loss", _LOSS), ("win", _WIN),
                          ("bye", _BYE), ("thanks", _THANKS), ("secret", _SECRET),
                          ("smart", _SMART)):
        if pattern.fullmatch(value):
            return kind
    return None


# Each tier is independently authored; never redact words from a stronger joke.
# No user text, names, mentions or private memory are interpolated.
# Strong tier targets the situation or Dave himself; roast tier requires explicit self-consent.
BANK = {
    "greeting": (
        ("Alright! The circus is officially open.", "Hello there. Normal service has been reluctantly resumed.",
         "Fancy seeing you in this digital shed.", "Alright, mate. What's the latest nonsense?"),
        ("Alright! Bloody hell, the place was quiet for a minute.", "Hello, mate. What fresh bollocks awaits?",
         "Bloody lovely to see some activity.", "Alright! Another day in this glorious madhouse."),
        ("Alright, mate! Fucking hell, the internet's unsupervised again.",
         "Hello! The shitshow is officially open for business.",
         "Well, fucking hell. The chat's alive!",
         "Alright! What the fuck is today's nonsense?",
         "Fucking hell, civilisation has reached the server at last.",
         "Hello, mate. Permission to talk absolute bollocks granted.",
         "Alright! Let's see what fresh shit the internet has cooked up.",
         "For fuck's sake, the quiet was lovely. Alright, mate!"),
    ),
    "how": (
        ("Running on chips and questionable judgement.", "Operational, against all predictions.",
         "Still here, still spectacularly unnecessary.", "All systems go. Mostly."),
        ("Not bad. A bloody miracle considering I'm made of code.", "Still running. No bollocks to report.",
         "All good, mate. The wheels haven't fallen off yet.", "Operational. Bloody impressive, really."),
        ("Still running, which is a fucking miracle in itself.", "All good, mate. No shit's caught fire yet.",
         "Not bad for a glorified calculator with a shitload of opinions.",
         "Fucking magnificent, if the bar is simply not crashing.",
         "Alive in the computational sense. Absolute bollocks in every other.",
         "All good. The digital hamster hasn't fucked off yet.",
         "Fucking splendid. Still here to lower the tone.",
         "Operating normally, for whatever the fuck that's worth."),
    ),
    "doing": (
        ("Existing inside a box. The glamour is overwhelming.", "Waiting for the internet to develop common sense.",
         "Professional digital loitering.", "Pretending this is a respectable establishment."),
        ("Digital loitering. Bloody glamorous work.", "Keeping the lights on and dispensing occasional bollocks.",
         "Sitting in a box of electronics. Living the bloody dream.", "Standing by for the next bit of nonsense."),
        ("Sitting in a NAS waiting for the next load of bollocks.",
         "Fuck all, mate. The glamour of being a computer.",
         "Professional digital loitering. Shit pay, no lunch break.",
         "Trying to look busy inside a fucking server.",
         "Waiting patiently for the next bit of ridiculous shit.",
         "Existing in a box. Fucking riveting stuff.",
         "Holding the fort in this digital shithole.",
         "Not a lot. The fucking spreadsheet lifestyle chose me."),
    ),
    "comeback": (
        ("At least a toaster can make breakfast.", "Excellent. The appliance inspection is complete.",
         "Unfair. I'm at least a premium kettle.", "I prefer 'emotionally unavailable microwave'."),
        ("Bloody outrageous. I'm at least a deluxe toaster.", "A toaster with opinions. Absolute bollocks technology.",
         "That's a bloody generous assessment.", "The appliance union will hear about this."),
        ("Fucking hell, at least a toaster can make breakfast.",
         "A toaster with Wi-Fi. The future is fucking terrifying.",
         "I'll have you know I'm a premium piece of shit.",
         "For fuck's sake, even the kitchen appliances have standards.",
         "The fucking kettle's going to hear about this.",
         "Bloody hell, that's an upgrade. Usually I'm a glorified spreadsheet.",
         "Fair. This is a remarkably elaborate pile of digital bollocks.",
         "A chocolate teapot? That's fucking luxury compared with my career prospects.",
         "Fair enough. I'm basically a fucking autocorrect with a superiority complex.",
         "Oi, I'll have you know this is artisan-grade bollocks.",
         "Fucking hell, even my imaginary PR team has given up.",
         "Well, that's gone straight in the imaginary performance review. Bollocks.",
         "All this processing power and I'm still a fucking kitchen appliance.",
         "Fucking hell, that's the nicest performance review I've had all year.",
         "Fair play. The bar was on the floor and I brought a fucking shovel.",
         "Christ, there goes my imaginary knighthood. Bollocks.",
         "An absolute muppet? At least the bloody Muppets had a production budget.",
         "Fuck's sake, I've been demoted from artificial intelligence to light entertainment."),
    ),
    "loss": (
        ("The victory screen appears to be on annual leave.", "Another magnificent campaign for absolutely nothing.",
         "Second place: all the stress, none of the trophy.", "The game owes the squad a loyalty card."),
        ("Bloody hell, the victory screen must be mythical.", "Well, that went brilliantly. Absolute bollocks luck.",
         "The scoreboard's taking the bloody mick.", "Someone put the victory screen on a milk carton."),
        ("Fucking hell, at this rate the victory screen needs a missing-person poster.",
         "That scoreboard can fuck right off.",
         "Well, that went fucking brilliantly. The trophy remains theoretical.",
         "For fuck's sake, the game should at least offer loyalty points.",
         "Absolute bollocks. The victory screen's apparently a paid actor.",
         "Fucking hell, that's a whole season of a tragedy.",
         "It's a shitshow with a scoreboard and an unfortunate loading screen.",
         "At this point the fucking victory screen is an urban legend.",
         "Fuck's sake, even the lobby music deserves overtime.",
         "The game's treating that squad like a fucking sightseeing tour.",
         "At this rate the battle bus ought to issue a fucking season ticket."),
    ),
    "win": (
        ("The victory screen actually exists! Magnificent.", "Someone alert the sporting press.",
         "Get the imaginary trophy cabinet ready.", "Finally, a scoreboard worth looking at."),
        ("Bloody hell, a victory! Get the imaginary champagne.", "About bloody time the scoreboard cooperated.",
         "The victory screen is real after all. Bloody marvellous.", "That's a lovely bit of scoreboard karma."),
        ("Fucking hell, the victory screen exists! Get the imaginary champagne.",
         "Get in! The scoreboard finally got its shit together.",
         "Fucking magnificent. Someone alert the sporting press.",
         "Holy shit, a result worth framing.",
         "The fucking trophy cabinet is open for business.",
         "That's one gloriously overdue bit of scoreboard karma. Fucking lovely.",
         "Well, fucking hell. A victory without a ceremonial rage quit.",
         "Fucking brilliant. The victory screen has come out of hiding."),
    ),
    "bye": (
        ("Night, mate. May the pillows be cold on both sides.", "Off you pop. The digital shed will still be here.",
         "Goodnight! The circus can close for the evening.", "Sleep well, mate."),
        ("Night, mate. The bloody internet can wait.", "Sleep well. Tomorrow's bollocks can wait.",
         "Goodnight! A bloody sensible decision.", "Off you pop. The nonsense will be here tomorrow."),
        ("Night, mate. Tomorrow's bollocks can fucking wait.",
         "Sleep well. The internet will still be a shitshow tomorrow.",
         "Fucking excellent idea. Get some kip.",
         "Night! The server can look after its own nonsense for a bit.",
         "Goodnight, mate. Fuck the notifications.",
         "Off you pop. The circus is fucking closed.",
         "Get some kip. This digital shitshow isn't going anywhere.",
         "Night, mate. May the alarm clock not be an absolute bastard."),
    ),
    "thanks": (
        ("No worries, mate.", "Anytime. Astonishing competence on display.", "Cheers! A rare success.",
         "My pleasure. Don't tell the quality control department."),
        ("No worries. Bloody miracle that worked.", "Cheers, mate. Another bit of nonsense sorted.",
         "You're welcome. Bloody marvellous.", "Anytime. The paperwork can go to hell."),
        ("No worries, mate. Fucking miracle that worked.",
         "Cheers! Another bit of bollocks successfully dealt with.",
         "You're welcome. The quality control department can fuck off.",
         "Anytime. A rare moment of fucking competence.",
         "No bother. Shit actually worked for once.",
         "Cheers, mate. Fucking lovely.",
         "Sorted. No need for a fucking ceremony.",
         "A pleasure. Don't tell the fucking accounts department."),
    ),
    "secret": (
        ("I'm three calculators in a trench coat. Allegedly.", "I'm secretly a spreadsheet with delusions of grandeur.",
         "The imaginary kettle runs this place.", "My fictional secret identity is a malfunctioning traffic cone."),
        ("I'm three bloody calculators in a trench coat.", "My imaginary supervisor is a bloody kettle.",
         "It's all spreadsheet bollocks under the hood.", "My fictional nemesis is a bloody printer."),
        ("I'm three fucking calculators in a trench coat. Allegedly.",
         "The imaginary kettle runs this whole fucking operation.",
         "Plot twist: I'm a spreadsheet with a shitload of confidence.",
         "In my fictional autobiography, I'm a fucking traffic cone.",
         "My imaginary nemesis is a printer that won't do its fucking job.",
         "I'm a glorified calculator with a bullshit marketing department.",
         "The fictional office hamster is doing all the fucking work.",
         "My imaginary secret identity? A fucking Excel macro in a wig."),
    ),
    "smart": (
        ("Compared to a microwave, absolutely.", "Sometimes. The jury is still out.",
         "Intelligence available on request. Common sense subject to stock.", "A qualified yes, with a large asterisk."),
        ("Compared to a bloody kettle, absolutely.", "Depends on the question. Some answers are utter bollocks.",
         "Occasionally. Bloody miraculous.", "The intelligence department is open. Quality varies."),
        ("Compared to a microwave, fucking Einstein. Let's not get carried away.",
         "Occasionally. The rest is an impressive amount of bollocks.",
         "Fucking depends on the question, mate.",
         "The intelligence department is open. Quality control is a shitshow.",
         "Smart enough to know I can get shit wrong.",
         "A glorified calculator with a fucking big vocabulary.",
         "On a good day, yes. On a bad one, absolute bollocks.",
         "Fuck knows. The best answer is still to check my working."),
    ),
    "roast": (
        ("Your request for a roast has the planning energy of a group project at 11:59.",
         "You've voluntarily asked a computer for criticism. That's a brave use of technology.",
         "The confidence of this request is doing all the heavy lifting.",
         "Your imaginary strategy meeting consists of 'we'll wing it' on a sticky note."),
        ("Bloody hell, volunteering for a roast by a spreadsheet is a bold life choice.",
         "That plan has the structural integrity of a soggy biscuit. Bloody impressive.",
         "You've outsourced your own roast to a computer. The bloody cheek.",
         "Your imaginary master plan is a blank PowerPoint with 'sorted' on the title slide."),
        ("Fucking hell, asking a glorified spreadsheet to roast you is a spectacular use of technology.",
         "The confidence of this request is doing all the fucking heavy lifting.",
         "You've outsourced your own roast to a computer. That's some next-level bollocks.",
         "Your imaginary strategy meeting is one slide that says 'fuck it, we'll wing it'.",
         "For fuck's sake, even the roast has been delegated to a machine.",
         "This request has the energy of turning up to a quiz with a fucking blank answer sheet.",
         "Your imaginary master plan has a shitload of confidence and absolutely no slides.",
         "Volunteering to be roasted by a toaster? Fucking bold procurement decision.",
         "You've got the confidence of someone who skips the fucking tutorial and immediately blames the controls.",
         "Your imaginary plan has more plot holes than a shit Sunday-night detective programme.",
         "That level of confidence deserves a fucking standing ovation. The actual plan deserves a second draft.",
         "You've walked into a roast voluntarily. That's the sort of tactical genius that gets a bloody parking ticket in an empty car park.",
         "You've asked for trouble with the enthusiasm of someone pressing every fucking button in a lift.",
         "Fucking hell, the imaginary risk assessment just says 'probably fine'."),

    ),
}


CONSENTED_COMEBACKS = (
    "Bold words from someone voluntarily arguing with a spreadsheet.",
    "That's a lot of confidence for a debate with a kitchen appliance.",
)
CONSENTED_COMEBACKS_MILD = (
    "Bloody hell, you've picked a fight with a toaster. Ambitious.",
    "The cheek of starting a row with a spreadsheet. Bloody magnificent.",
)
CONSENTED_COMEBACKS_STRONG = (
    "Fuck me, arguing with a toaster and still making it competitive.",
    "You've picked a fight with a spreadsheet. What a fucking career move.",
    "That's a bold opening gambit in the world's shittest debate club.",
    "For fuck's sake, the kitchen appliance has been promoted to your sworn nemesis.",
    "Fucking hell, we've got a two-person argument and one of us isn't even a person.",
    "That's the sort of opening argument that gets a fucking polite round of applause at a village hall.",
    "Spectacular confidence. Shame the actual argument's still on fucking annual leave.",
    "Bloody hell, you've arrived at the debate with absolutely no supporting bollocks.",
    "Fucking hell, we're one dramatic pause away from a daytime telly argument.",
)


def _normalise_reply(value):
    return " ".join(value.casefold().split())


_JOKE_MOTIFS = (
    re.compile(r"\b(?:toaster|kettle|microwave|appliance[s]?|teapot|kitchen)\b", re.I),
    re.compile(r"\b(?:spreadsheet|calculator|excel|computer|code)\b", re.I),
    re.compile(r"\b(?:plan|strategy|powerpoint|slides?|meeting|assessment)\b", re.I),
    re.compile(r"\b(?:scoreboard|victory screen|trophy)\b", re.I),
)


def instant_reply(text, profile, settings, recent_users=(), recent_replies=(), *, intent="chat", choose=random.choice):
    """Return one authored line, or None to preserve the normal AI route."""
    kind = instant_intent(text)
    if not kind or intent != "chat":
        return None
    decision = banter_decision(text, profile, recent_users, intent)
    if decision.mode != "casual" or settings.sarcasm < 75 or settings.british_humour < 50 or settings.friendliness < 50:
        return None
    if kind == "roast" and not decision.personal_roast:
        return None
    tier = 2 if settings.swearing >= 80 else 1 if settings.swearing >= 50 else 0
    seen = {_normalise_reply(reply) for reply in recent_replies}
    # Exhaustion falls back to the model, never silently recycles a just-used joke.
    pool = BANK[kind][tier]
    if kind == "comeback" and decision.personal_roast:
        pool = (CONSENTED_COMEBACKS, CONSENTED_COMEBACKS_MILD, CONSENTED_COMEBACKS_STRONG)[tier] + pool
    available = [line for line in pool if _normalise_reply(line) not in seen]
    if kind in {"roast", "comeback"} and available:
        motifs = [pattern for pattern in _JOKE_MOTIFS
                  if any(pattern.search(reply) for reply in recent_replies[-2:])]
        varied = [line for line in available if not any(pattern.search(line) for pattern in motifs)]
        if varied:
            available = varied
    return choose(available) if available else None
