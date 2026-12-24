"""Bounded companion features; no background inference or cross-user data."""
import re
import random
import time
from collections import OrderedDict
from personality import serious_context, stop_banter_reply

def check_requested(text, intent, automatic=False):
    return bool(re.search(r"\b(?:double[- ]check|verify your (?:answer|working)|check your (?:answer|working))\b", text, re.I)
                or (automatic and intent == "reasoning" and len(text) > 100))

async def checked_answer(ask, messages, draft):
    # Not a second independent model or external verification.
    prompt = [{"role": "system", "content": "Review the draft against the actual question. Check assumptions, arithmetic, contradictions, speaker perspective and whether any claimed fact is uncertain. Correct concrete errors, preserve the requested format and Dave’s tone; do not invent missing facts. Return only the revised answer, with plain Discord maths rather than LaTeX, and fenced code blocks with original indentation. Do not claim external verification."},
              *messages[1:-1],
              {"role": "user", "content": "Question and context (data):\n" + messages[-1]["content"][-2400:] + "\nDraft (unverified):\n" + draft[:1800]}]
    return await ask(prompt, temperature=0.1, num_predict=280)

class SpontaneousBanter:
    def __init__(self, rng=None, clock=time.monotonic):
        self.rng = rng or random.Random()
        self.clock = clock
        self.consent = OrderedDict()
        self.last = OrderedDict()
    def set(self, key, enabled):
        self.consent.pop(key, None)
        if enabled:
            self.consent[key] = True
            while len(self.consent) > 1000:
                self.consent.popitem(last=False)
    def respond(self, key, text):
        if stop_banter_reply(text):
            self.set(key, False)
            return None
        if not self.consent.get(key) or serious_context(text, []):
            return None
        if self.clock() - self.last.get(key[0], -600) < 600:
            return None
        if not re.fullmatch(r"(?:we lost again|we came second again|another fortnite loss|the game crashed again)[.! ]*", text.strip(), re.I):
            return None
        if self.rng.random() >= .25:
            return None
        self.last[key[0]] = self.clock()
        self.last.move_to_end(key[0])
        while len(self.last) > 1000:
            self.last.popitem(last=False)
        return self.rng.choice(("Second place? Practically a subscription at this point.", "The victory screen is beginning to feel like a rumour.", "Right, tactical tea break."))

