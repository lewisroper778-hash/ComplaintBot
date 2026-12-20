"""Bounded, local conversational entertainment. No network, model or database calls."""
import re
import time
import random
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass

from personality import banter_decision

QUIZ = (
    ("Which planet is known as the Red Planet?", ("Mars", "Venus", "Jupiter"), 0),
    ("How many sides does a hexagon have?", ("Five", "Six", "Eight"), 1),
    ("Which instrument measures atmospheric pressure?", ("Thermometer", "Compass", "Barometer"), 2),
    ("Which ocean is the largest?", ("Atlantic", "Pacific", "Indian"), 1),
    ("Which aircraft family includes the A321?", ("A320", "A330", "A350"), 0),
    ("What does a knot measure?", ("Distance", "Pressure", "Speed"), 2),
    ("Which gas makes up most of Earth's atmosphere?", ("Oxygen", "Nitrogen", "Carbon dioxide"), 1),
    ("What is the capital of Iceland?", ("Reykjavík", "Oslo", "Helsinki"), 0),
    ("Which chess piece moves in an L shape?", ("Bishop", "Rook", "Knight"), 2),
    ("Which aircraft control surface primarily controls roll?", ("Ailerons", "Rudder", "Elevator"), 0),
    ("Which Finnish word describes a steam or heat bathing room?", ("Sisu", "Sauna", "Suomi"), 1),
    ("What is the smallest prime number?", ("One", "Two", "Three"), 1),
    ("Which planet has the shortest orbital period around the Sun?", ("Mercury", "Earth", "Venus"), 0),
    ("Which of these is measured in joules?", ("Power", "Pressure", "Energy"), 2),
    ("Which ocean lies between Africa and Australia?", ("Atlantic", "Indian", "Arctic"), 1),
    ("What is the chemical symbol for silver?", ("Ag", "Si", "Au"), 0),
    ("What is the primary purpose of aircraft flaps during landing?", ("Increase lift and drag", "Increase cabin pressure", "Steer the nose wheel"), 0),
    ("How many bits are in one byte?", ("Four", "Eight", "Sixteen"), 1),
    ("Which city is the capital of Norway?", ("Stockholm", "Helsinki", "Oslo"), 2),
    ("Which keyboard shortcut commonly pastes copied text on Windows?", ("Ctrl+V", "Ctrl+X", "Ctrl+Z"), 0),
    ("Which game uses the terms check and checkmate?", ("Draughts", "Chess", "Backgammon"), 1),
)
RIDDLES = (
    ("What has keys but opens no locks?", ("piano", "a piano", "keyboard", "a keyboard")),
    ("What gets wetter the more it dries?", ("towel", "a towel")),
    ("What has a neck but no head?", ("bottle", "a bottle")),
    ("What has hands but cannot clap?", ("clock", "a clock")),
    ("What can travel around the world while staying in a corner?", ("stamp", "a stamp", "postage stamp")),
)
CHOICES = (
    ("Only be able to speak in airport announcements", "Only be able to walk backwards in supermarkets"),
    ("Have a tiny trumpet play whenever you sit down", "Have a foghorn announce every sneeze"),
    ("Always find one extra sock", "Always lose the teaspoon you just put down"),
    ("Have every loading screen narrated by a dramatic sports commentator", "Hear lift music whenever you win a game"),
    ("Fly everywhere in a plane shaped like a duck", "Drive everywhere in a car that quacks at roundabouts"),
)


def normalise(text):
    text = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    return re.sub(r"[.!?]+$", "", text.strip()).casefold().replace("’", "'")


# All names are supplied by the players, not taken from a celebrity catalogue.
# Only an explicit game title (or an explicit follow-up) opens this route.
_PARTY_PREFIX = re.compile(
    r"^(?:(?:hey|hi|oi)\s+)?(?:dodgy\s+)?dave[\s,!:]+", re.I)
_PARTY_START = re.compile(
    r"^(?:(?:please\s+)?(?:let['’]?s play|play|do|answer)\s+)?"
    r"(?:kiss\s*[,/–-]?\s*marry\s*[,/–-]?\s*(?:kill|eliminate)|"
    r"marry\s*[,/–-]?\s*kiss\s*[,/–-]?\s*(?:kill|eliminate)|kmk|fmk)"
    r"(?=$|[\s:?!,.])\s*[:?!,.]*\s*(?:with\b\s*)?(.*)$", re.I | re.S)
_PARTY_FOLLOW = re.compile(
    r"^(?:answer (?:the|that) question[,: ]*)?"
    r"(?:who would you kiss\s*[,? ]*who would you marry\s*[,? ]*(?:and\s+)?who would you (?:kill|eliminate)|"
    r"who would you kiss[ ,]+marry[ ,]+(?:and )?(?:kill|eliminate)|"
    r"answer (?:the |that )?kmk(?: question)?|give (?:me|us) (?:your|the) (?:kmk|kiss marry kill) (?:choices|answer))"
    r"[.!?]*$", re.I)
_OTHER_PARTY = {
    "truth_dare": r"(?:truth or dare|(?:let['’]?s play|play) truth or dare)",
    "two_truths": r"(?:two truths and a lie|(?:let['’]?s play|play) two truths and a lie)",
    "never": r"(?:never have i ever|(?:let['’]?s play|play) never have i ever)",
    "this_that": r"(?:this or that|(?:let['’]?s play|play) this or that)",
}
_TRUTHS = (
    (("An octopus has three hearts.", "A hexagon has six sides.", "The Moon is larger than Earth."), 2),
    (("Venus is a planet.", "A triangle has four sides.", "Water freezes at 0°C at standard pressure."), 1),
    (("A square has five sides.", "Mars is known as the Red Planet.", "A kilometre is 1,000 metres."), 0),
)
_TRUTH_PROMPTS = ("What's your most ridiculous gaming fail?", "What's the silliest thing that makes you laugh?",
                  "What harmless opinion would you defend forever?")
_DARES = ("Describe your day using only three emojis.", "Invent a terrible name for a fictional airline.",
          "Write a dramatic one-line review of a sandwich.")
_NEVER_PROMPTS = ("Never have I ever walked into a room and forgotten why.",
                  "Never have I ever lost a game and blamed the controller.",
                  "Never have I ever laughed at my own terrible joke.")


def _party_text(text):
    return _PARTY_PREFIX.sub("", text.strip()).strip()


def _party_start(text):
    return _PARTY_START.fullmatch(_party_text(text))


def _party_follow(text):
    return bool(_PARTY_FOLLOW.fullmatch(_party_text(text)))


def _name_list(text):
    """Split names, respecting quoted names containing separators; preserve spelling."""
    if len(text) > 600:
        return ()
    text = re.sub(r"^with\s+", "", text.strip(), flags=re.I)
    # Double quotes permit literally any separator inside a name. Apostrophes
    # (O'Connor, D’Angelo) are ordinary letters/punctuation, not quote delimiters.
    out, buf, quoted, i = [], [], False, 0
    while i < len(text):
        c = text[i]
        if c == '"':
            if quoted and text[i:i+2] == '""':
                buf.append('"')
                i += 2
                continue
            quoted = not quoted
        elif not quoted and (c in ",;|\n" or text[i:i+5].casefold() == " and "):
            out.append("".join(buf).strip())
            buf = []
            if c not in ",;|\n":
                i += 4
        else:
            buf.append(c)
        i += 1
    if quoted:
        return ()
    out.append("".join(buf).strip())
    # Oxford commas create one empty field before "and".
    out = [name for name in out if name]
    if len(out) != 3:
        return ()
    if any(len(n) > 120 or not any(c.isalnum() for c in n)
           or any(unicodedata.category(c) in {"Cc", "Cs"} for c in n)
           or re.search(r"https?://|<[@#]|\x60", n, re.I) for n in out):
        return ()
    if len({unicodedata.normalize("NFC", n).casefold() for n in out}) != 3:
        return ()
    return tuple(out)


def _display(value):
    # Literal user-supplied names/options; no markdown injection or mentions.
    return re.sub(r"([\\*_~|<>\[\]#!])", r"\\\1", value).replace("@", "@\u200b")


def _choice_options(text):
    match = re.fullmatch(r"(?:would you rather|this or that)\s*[: ,]+(.+?)\s+or\s+(.+?)[?]?",
                         _party_text(text), re.I)
    if not match:
        return ()
    options = tuple(m.strip() for m in match.groups())
    # Only route short, harmless game choices; serious or violent choices are
    # handled by normal safeguards instead of randomly recommending an action.
    if any(not x or len(x) > 100 or re.search(r"\b(?:kill|hurt|harm|suicide|attack|die|overdose|steal|rape|murder)\b|https?://|<[@#]|\x60", x, re.I)
           for x in options):
        return ()
    return options


def game_request(text):
    """Explicit requests only: never hijack an unrelated factual query."""
    if _party_start(text) or _party_follow(text):
        return "kmk"
    if _choice_options(text):
        return "custom_choice"
    text = normalise(_party_text(text))
    for kind, pattern in _OTHER_PARTY.items():
        if re.fullmatch(pattern, text):
            return kind
    patterns = {
        "quiz": r"(?:quiz me|(?:give|start|do|play|host) (?:me |us )?(?:a |an |some )?(?:trivia|quiz|trivia quiz)|(?:let's|lets) (?:play|do) (?:a )?quiz)",
        "riddle": r"(?:(?:tell|give|ask) (?:me|us) (?:a |another )riddle|(?:let's|lets) (?:do|play) a riddle|another riddle)",
        "choice": r"(?:(?:give|ask) (?:me|us) (?:a )?would you rather(?: question)?|(?:let's|lets) play would you rather|would you rather)",
        "number": r"(?:(?:let's|lets) play (?:a )?(?:guessing game|guess the number|game)|(?:start|play) (?:a )?(?:guessing game|guess the number)|guess the number)",
    }
    for kind, pattern in patterns.items():
        if re.fullmatch(pattern, text):
            return kind
    return None


@dataclass
class Game:
    kind: str
    items: tuple
    touched: float
    index: int = 0
    score: int = 0
    attempts: int = 0


class ConversationGames:
    """Ephemeral, per-channel/user LRU with expiry; caller holds the user lock."""
    def __init__(self, capacity=128, ttl=900, rng=None, clock=time.monotonic):
        self.capacity = max(1, capacity)
        self.ttl = ttl
        self.rng = rng or random.Random()
        self.clock = clock
        self.games = OrderedDict()
        # Only explicit, public game choices; no profile or conversation data.
        self.party_rounds = OrderedDict()

    def clear(self, key):
        self.games.pop(key, None)
        if key[0] in self.party_rounds and self.party_rounds[key[0]][0] == key:
            self.party_rounds.pop(key[0], None)

    def _prune(self, now):
        for channel, (_, _, touched) in list(self.party_rounds.items()):
            if now - touched >= self.ttl:
                self.party_rounds.pop(channel, None)
        for key, state in list(self.games.items()):
            if now - state.touched >= self.ttl:
                self.clear(key)

    def _start(self, key, kind, now, recent_replies=()):
        # Exclude the previous opening prompt where possible; sample unique quiz rounds.
        prev = self.games.get(key)
        bank = {"quiz": QUIZ, "riddle": RIDDLES, "choice": CHOICES, "two_truths": _TRUTHS, "this_that": CHOICES}.get(kind)
        if bank:
            options = list(bank)
            if prev and prev.kind == kind and prev.items[0] in options:
                options.remove(prev.items[0])
            # The last delivered replies are already scoped by the caller.
            # Avoid the last few exact questions, even after a completed game.
            fresh = [item for item in options if not any(
                (item[0] if isinstance(item[0], str) else item[0][0]) in reply
                for reply in recent_replies)]
            count = 3 if kind == "quiz" else 1
            items = tuple(self.rng.sample(fresh if len(fresh) >= count else options, count))
        elif kind in {"truth_dare", "never", "kmk"}:
            items = ((),)
        else:
            items = (self.rng.randint(1, 20),)
        state = Game(kind, items, now)
        self.games[key] = state
        self.games.move_to_end(key)
        while len(self.games) > self.capacity:
            self.games.popitem(last=False)
        return state

    def _question(self, state):
        item = state.items[state.index]
        if state.kind == "quiz":
            question, options, _ = item
            return f"**Question {state.index + 1}/3:** {question}\n" + "\n".join(
                f"{letter}) {option}" for letter, option in zip("ABC", options))
        if state.kind == "riddle":
            return item[0] + "\nReply with your guess, or say ‘I give up’."
        if state.kind == "truth_dare":
            return "Truth or dare? Your choice."
        if state.kind == "never":
            return " ".join(("Your round (not a claim about me):", self.rng.choice(_NEVER_PROMPTS))) + " Have you?"
        if state.kind == "two_truths":
            return "Two truths and a lie — spot the lie:\n" + "\n".join(
                f"{letter}) {statement}" for letter, statement in zip("ABC", item[0]))
        if state.kind in {"choice", "this_that"}:
            return f"Would you rather…\nA) {item[0]}\nB) {item[1]}?"
        return "I'm thinking of a number between 1 and 20. Five guesses. Reply with your number."

    def _kmk(self, key, text, now, cheeky, swear):
        match = _party_start(text)
        follow = _party_follow(text)
        if match and not match[1].strip():
            self.clear(key)
            self._start(key, "kmk", now)
            return 'Give me three names, separated by commas. Anyone you like.'
        if follow:
            round_ = self.party_rounds.get(key[0])
            if not round_:
                return "Give me the three names first, then I'll make my picks."
            names = round_[1]
        else:
            if not match and ("?" in text or re.match(r"^(?:how|why|what|when|where|who|please|can you|could you|i want|i will)\b", _party_text(text), re.I)):
                return None
            names = _name_list(match[1] if match else _party_text(text))
            if not names:
                if not match:
                    return None
                self.clear(key)
                self._start(key, "kmk", now)
                return 'I need three different names, separated by commas. Put names containing commas or “and” in double quotes.'
            self.games.pop(key, None)
            names = tuple(self.rng.sample(names, 3))
            self.party_rounds[key[0]] = (key, names, now)
            self.party_rounds.move_to_end(key[0])
            while len(self.party_rounds) > self.capacity:
                self.party_rounds.popitem(last=False)
        intro = self.rng.choice(("Bloody hell, what a line-up.", "Well, fuck me, that's a decision.")) if swear else (
            self.rng.choice(("Right, here goes.", "What a line-up.")) if cheeky else "My game picks:")
        return (f"{intro}\nKiss: **{_display(names[0])}**\nMarry: **{_display(names[1])}**"
                f"\nEliminate (game only): **{_display(names[2])}**")

    def respond(self, key, text, profile, settings, recent=(), recent_replies=()):
        now = self.clock()
        self._prune(now)
        decision = banter_decision(text, profile, recent)
        if decision.mode == "serious":
            self.clear(key)
            return None
        value = normalise(_party_text(text))
        state = self.games.get(key)
        start = game_request(text)
        cheeky = decision.mode == "casual" and settings.sarcasm >= 75
        swear = cheeky and settings.swearing >= 80
        if re.fullmatch(r"(?:stop|quit|end|cancel) (?:the )?(?:game|quiz|riddle)|stop playing", value):
            self.clear(key)
            return "Game stopped. Back to normal chat."
        if not state and not start and cheeky and re.fullmatch(r"(?:i(?:'m| am) bored|entertain (?:me|us))", value):
            start = "choice"
        if start == "kmk" or (state and state.kind == "kmk" and not start):
            answer = self._kmk(key, text, now, cheeky, swear)
            if answer is not None:
                return answer
            # Do not swallow unrelated conversation while waiting for names.
            return None
        if start == "custom_choice":
            self.clear(key)
            pick = self.rng.choice(_choice_options(text))
            return ("I'll go with " + _display(pick) + (". Sod the other option." if swear else "."))
        if start:
            state = self._start(key, start, now, recent_replies)
            prefix = "Right, let's have a go. " if cheeky else ""
            return prefix + self._question(state)
        if state is None:
            return None
        # Answer shapes are narrow so unrelated chat, questions and utilities fall through.
        surrender = value in {"i give up", "give up", "pass", "skip", "tell me the answer"}
        item = state.items[state.index]
        guess = re.sub(r"^(?:my (?:guess|answer) is|i guess|i think it(?:'s| is)|answer:|guess:)\s+", "", value)
        explicit = guess != value
        if state.kind == "truth_dare":
            if value not in {"truth", "dare"}:
                return None
            self.clear(key)
            return self.rng.choice(_TRUTH_PROMPTS if value == "truth" else _DARES)
        if state.kind == "never":
            if value not in {"i have", "i haven't", "never", "have", "haven't", "yes", "no"}:
                return None
            self.clear(key)
            return "Fair enough! Another round whenever you're ready."
        if state.kind == "two_truths":
            if surrender or guess in {"a", "b", "c", "1", "2", "3"}:
                index = item[1]
                self.clear(key)
                return f"The lie is **{chr(65+index)}) {item[0][index]}**"
            return None
        if state.kind in {"quiz", "choice", "this_that"}:
            options = item[1] if state.kind == "quiz" else item
            option = next((i for i, label in enumerate(options) if guess == label.casefold()), None)
            if option is None and re.fullmatch("[abc]" if state.kind == "quiz" else "[ab]", guess):
                option = ord(guess) - ord("a")
            if option is None and not surrender:
                return None
            if state.kind in {"choice", "this_that"}:
                self.clear(key)
                if surrender:
                    return "Fair enough. Both options were ridiculous."
                return ("Excellent. Absolute chaos awaits." if cheeky else "Interesting choice!") + f" You picked {options[option].lower()}."
            correct = option == item[2]
            state.score += int(correct)
            feedback = ("Bloody hell, correct!" if swear else "Correct!") if correct else f"Answer: {options[item[2]]}."
            state.index += 1
            if state.index == len(state.items):
                self.clear(key)
                return f"{feedback} Final score: **{state.score}/3**. Say ‘quiz me’ for another round."
            state.touched = now
            self.games.move_to_end(key)
            return feedback + "\n" + self._question(state)
        if state.kind == "riddle":
            if surrender or guess in item[1]:
                self.clear(key)
                return (f"The answer is **{item[1][0]}**." if surrender else "Correct! Nicely done.")
            if not explicit:
                return None
            state.attempts += 1
            if state.attempts >= 3:
                self.clear(key)
                return f"The answer is **{item[1][0]}**. Good effort!"
            feedback = "Not quite. Have another crack." if cheeky else "Not quite. Try again."
        else:
            if surrender:
                self.clear(key)
                return f"The number was **{item}**."
            if not re.fullmatch(r"\d{1,2}", guess) or not 1 <= int(guess) <= 20:
                return None
            number = int(guess)
            state.attempts += 1
            if number == item or state.attempts >= 5:
                self.clear(key)
                return "Correct!" if number == item else f"Out of guesses! The number was **{item}**."
            feedback = f"{'Higher' if number < item else 'Lower'}. {5-state.attempts} guesses left."
        state.touched = now
        self.games.move_to_end(key)
        return feedback

@dataclass
class GroupRound:
    host: int
    items: tuple
    touched: float
    index: int = 0
    scores: dict = None
    attempted: set = None

    def __post_init__(self):
        self.scores = {}
        self.attempted = set()


class GroupQuiz:
    """Explicit channel game, ephemeral scores, one answer per person per round."""
    def __init__(self, capacity=64, ttl=900, rng=None, clock=time.monotonic):
        self.rounds = OrderedDict()
        self.capacity, self.ttl, self.rng, self.clock = capacity, ttl, rng or random.Random(), clock

    def clear(self, key):
        channel, user = key
        state = self.rounds.get(channel)
        if state and state.host == user:
            self.rounds.pop(channel, None)
        elif state:
            state.scores.pop(user, None)
            state.attempted.discard(user)

    def question(self, state):
        q, options, _ = state.items[state.index]
        return f"**Group quiz {state.index + 1}/{len(state.items)}:** {q}\n" + "\n".join(f"{letter}) {answer}" for letter, answer in zip("ABC", options)) + "\nSay Dave quiz answer A/B/C."

    def leaderboard(self, state):
        ordered = sorted(state.scores.values(), key=lambda x: -x[1])
        return "**Group quiz scores:**\n" + ("\n".join(f"{_display(name)} — {score}" for name, score in ordered[:10]) or "No correct answers yet.")

    def respond(self, key, name, text):
        value = normalise(_party_text(text))
        start = bool(re.fullmatch(r"(?:(?:start|host|play) (?:a )?)?(?:group|multiplayer) quiz", value))
        action = re.fullmatch(r"(?:group )?quiz (?:answer ([abc])|(leaderboard|scores|skip|stop))", value)
        if not start and not action:
            return None
        channel, user = key
        now = self.clock()
        for ch, item in list(self.rounds.items()):
            if now - item.touched >= self.ttl:
                self.rounds.pop(ch, None)
        state = self.rounds.get(channel)
        if start:
            if state:
                return "There's already a group quiz in this channel. " + self.question(state)
            state = GroupRound(user, tuple(self.rng.sample(QUIZ, 5)), now)
            self.rounds[channel] = state
            while len(self.rounds) > self.capacity:
                self.rounds.popitem(last=False)
            return "Right, everyone can join in. First correct answer wins the round!\n" + self.question(state)
        if not state:
            return "No group quiz running. Say Dave start group quiz."
        answer, control = action.groups()
        if control in {"leaderboard","scores"}:
            return self.leaderboard(state)
        if control in {"skip","stop"} and user != state.host:
            return "Only the quiz host can skip or stop this round."
        if control == "stop":
            self.rounds.pop(channel, None)
            return "Group quiz stopped.\n" + self.leaderboard(state)
        q, options, correct = state.items[state.index]
        if answer:
            if user in state.attempted:
                return "You've already guessed this question. Wait for the next round."
            if len(state.attempted) >= 100:
                return "This round has reached its participant limit."
            state.attempted.add(user)
            if ord(answer)-97 != correct:
                return "Not quite — another player can have a go."
            label = " ".join(name.split())[:60] or "Player"
            previous = state.scores.get(user, (label, 0))[1]
            state.scores[user] = (label, previous + 1)
            feedback = f"Correct, {_display(label)}! **{options[correct]}**."
        else:
            feedback = f"The answer was **{options[correct]}**."
        state.index += 1
        state.touched = now
        state.attempted.clear()
        if state.index >= len(state.items):
            self.rounds.pop(channel, None)
            return feedback + "\n" + self.leaderboard(state)
        return feedback + "\n" + self.question(state)
