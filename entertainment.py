"""Bounded, local conversational entertainment. No network, model or database calls."""
import re
import time
import random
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


def game_request(text):
    """Explicit requests only: never hijack an unrelated factual query."""
    text = normalise(text)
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

    def clear(self, key):
        self.games.pop(key, None)

    def _prune(self, now):
        for key, state in list(self.games.items()):
            if now - state.touched >= self.ttl:
                self.clear(key)

    def _start(self, key, kind, now, recent_replies=()):
        # Exclude the previous opening prompt where possible; sample unique quiz rounds.
        prev = self.games.get(key)
        bank = {"quiz": QUIZ, "riddle": RIDDLES, "choice": CHOICES}.get(kind)
        if bank:
            options = list(bank)
            if prev and prev.kind == kind and prev.items[0] in options:
                options.remove(prev.items[0])
            # The last delivered replies are already scoped by the caller.
            # Avoid the last few exact questions, even after a completed game.
            fresh = [item for item in options if not any(item[0] in reply for reply in recent_replies)]
            count = 3 if kind == "quiz" else 1
            items = tuple(self.rng.sample(fresh if len(fresh) >= count else options, count))
        else:
            items = (self.rng.randint(1, 20),)
        state = Game(kind, items, now)
        self.games[key] = state
        self.games.move_to_end(key)
        while len(self.games) > self.capacity:
            self.games.popitem(last=False)
        return state

    @staticmethod
    def _question(state):
        item = state.items[state.index]
        if state.kind == "quiz":
            question, options, _ = item
            return f"**Question {state.index + 1}/3:** {question}\n" + "\n".join(
                f"{letter}) {option}" for letter, option in zip("ABC", options))
        if state.kind == "riddle":
            return item[0] + "\nReply with your guess, or say ‘I give up’."
        if state.kind == "choice":
            return f"Would you rather…\nA) {item[0]}\nB) {item[1]}?"
        return "I'm thinking of a number between 1 and 20. Five guesses. Reply with your number."

    def respond(self, key, text, profile, settings, recent=(), recent_replies=()):
        now = self.clock()
        self._prune(now)
        decision = banter_decision(text, profile, recent)
        if decision.mode == "serious":
            self.clear(key)
            return None
        value = normalise(text)
        state = self.games.get(key)
        start = game_request(text)
        cheeky = decision.mode == "casual" and settings.sarcasm >= 75
        swear = cheeky and settings.swearing >= 80
        if re.fullmatch(r"(?:stop|quit|end|cancel) (?:the )?(?:game|quiz|riddle)|stop playing", value):
            self.clear(key)
            return "Game stopped. Back to normal chat."
        if not state and not start and cheeky and re.fullmatch(r"(?:i(?:'m| am) bored|entertain (?:me|us))", value):
            start = "choice"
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
        if state.kind in {"quiz", "choice"}:
            options = item[1] if state.kind == "quiz" else item
            option = next((i for i, label in enumerate(options) if guess == label.casefold()), None)
            if option is None and re.fullmatch("[abc]" if state.kind == "quiz" else "[ab]", guess):
                option = ord(guess) - ord("a")
            if option is None and not surrender:
                return None
            if state.kind == "choice":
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
