"""Lightweight explicitly requested group games, no background model calls."""
import random
from collections import OrderedDict
import time
import re

WYR=("Would you rather have unlimited Minecraft diamonds or never lose a Fortnite match?",
     "Would you rather fly to Iceland every weekend or have unlimited flights anywhere once a year?",
     "Would you rather have Dave narrate your gaming or commentate on your cooking?")
CHALLENGES=("Fortnite Zero Build: win a match without using the same weapon twice in a row.",
            "Minecraft: build a tiny airfield using only blocks from your first inventory.",
            "Minecraft: have each player design a room in a shared base in ten minutes.")
MYSTERIES=(("A hotel guest disappears. Their keycard shows they left, but the receptionist saw nobody leave. How?",
             "They left through an unmonitored side exit."),
            ("A plane lands with no passengers and no pilot on board, yet nothing is wrong. Why?",
             "It is an unmanned aircraft."))
class Party:
    def __init__(self,rng=None):
        self.rng=rng or random.Random()
        self.active=OrderedDict()
    def respond(self,key,text):
        value=re.sub(r"^(?:dodgy )?dave[,!: ]+","",text.strip().lower()).rstrip(".!?")
        if value in ("would you rather","start would you rather"):
            return self.rng.choice(WYR)
        if value in ("gaming challenge","give us a gaming challenge"):
            return self.rng.choice(CHALLENGES)
        if value in ("conversation starter","start a conversation"):
            return self.rng.choice(("What's one game you'd erase from your memory just to experience it again?",
                                    "If you could fly anywhere tomorrow, where would you go?",
                                    "What's the most ridiculous thing you've seen in a game?"))
        if value in ("start mystery","start detective game"):
            q,a=self.rng.choice(MYSTERIES)
            self.active[key[0]]=(time.monotonic(),a)
            self.active.move_to_end(key[0])
            while len(self.active)>64:self.active.popitem(last=False)
            return q+" Say Dave mystery reveal to see the answer."
        if value=="mystery reveal":
            item=self.active.pop(key[0],None)
            return item[1] if item and time.monotonic()-item[0]<900 else "No active mystery."
        return None
