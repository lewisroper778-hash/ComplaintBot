"""Fixed, owner-approved photo collections and independent shuffle bags."""
import random

EXTRA_SELFIES = (
    "Dave_Selfie_Street.jpg",
    "Dave_Selfie_Airport.jpg",
    "Dave_Selfie_Market.webp",
    "Dave_Selfie_Sofa.webp",
    "Dave_Selfie_Football.webp",
    "Dave_Selfie_Coffee.webp",
    "Dave_Selfie_Park.webp",
    "Dave_Selfie_Cafe.webp",
)
COUPLES = ("Dave_Harry_Couple_Sofa.webp", "Dave_Harry_Couple_Morning.webp")


class PhotoRotation:
    """Every available photo is used once per cycle; no adjacent repeats.

    Different collections have independent, process-local state. The caller
    supplies a fixed list of validated paths and stable attachment names.
    """
    def __init__(self, shuffle=random.shuffle):
        self.shuffle = shuffle
        self.state = {}

    def select(self, gallery, candidates):
        candidates = tuple(dict.fromkeys(candidates))
        if not candidates:
            return None, None
        key = frozenset(candidates)
        previous_key, bag, last = self.state.get(gallery, (None, [], None))
        if previous_key != key or not bag:
            bag = list(candidates)
            self.shuffle(bag)
            # Pop from the end; avoid a duplicate at the cycle boundary.
            if len(bag) > 1 and bag[-1] == last:
                bag[-1], bag[0] = bag[0], bag[-1]
        chosen = bag.pop()
        self.state[gallery] = (key, bag, chosen)
        return chosen
