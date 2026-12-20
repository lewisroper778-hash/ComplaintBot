"""Strict CPU-cheap word-problem helpers. Unrecognised prose goes to chat."""
import re
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

from brain import plain
from calculator import format_result

_NUMBER = r"\d{1,7}(?:\.\d{1,4})?"
_COUNT = r"\d{1,7}"
_ORDINALS = ("first", "second", "third", "fourth")


def _decimal(value, places=2):
    return str((Decimal(value.numerator) / Decimal(value.denominator)).quantize(
        Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def _number(value):
    return Fraction(value.replace(",", ""))


# Only consume a recognised complete problem. Do not ignore unknown clauses.
_START = re.compile(
    rf"(?:an?|the) (?:airbus|boeing|aircraft|plane|airliner)(?: [a-z0-9-]{{1,12}})? has (?P<seats>{_COUNT}) seats"
    rf"(?: and departs(?: [a-z]+(?: [a-z]+){{0,2}})? with|,? with) (?P<load>{_NUMBER})% of (?:its |the )?seats occupied\.\s*", re.I)
_STOP = re.compile(
    rf"at (?:its|the) (?P<order>first|second|third|fourth) stop,? "
    rf"(?P<leave>{_NUMBER})(?P<percent>% of(?: the)?)? passengers (?:disembark|get off|leave)"
    rf"(?P<round>,? rounded down to (?:the )?nearest whole passenger)?"
    rf",? and (?P<join>{_COUNT})(?: new)?(?: passengers)? (?:board|get on)\.\s*", re.I)
_BAGGAGE = re.compile(rf"each (?:remaining )?passenger has an? (?:average )?baggage allowance of (?P<kg>{_NUMBER}) kg\.\s*", re.I)
_FUEL = re.compile(
    rf"if the (?:aircraft|plane) burns (?P<rate>\d{{1,3}}(?:,\d{{3}})+|{_NUMBER}) kg of fuel per hour during a "
    rf"(?P<hours>\d{{1,3}})[ -]hours?(?:[ -](?:and )?(?P<mins>\d{{1,2}})[ -]minutes?)? flight,? how much fuel does it burn\?", re.I)
_QUESTIONS = (
    r"how many passengers (?:are )?(?:onboard|on board|remain) after (?:each|the final|the last) stop\?",
    r"what is the final load factor(?: to two decimal places)?\?",
    r"what is the combined baggage allowance in kilograms\?",
    r"how many empty seats remain\?",
)
_TRAILER = re.compile(r"(?:show your calculations(?:, check your answers)?(?: and explain why baggage allowance isn't necessarily the actual baggage weight)?\.?)?", re.I)


def passenger_manifest(text):
    """Solve complete seat/occupancy/stop exercises using exact fractions.

    This is deliberately a word-problem subset, not aircraft operational advice.
    """
    value = " ".join(plain(text).split())
    if len(value) > 1200:
        return None
    start = _START.match(value)
    if not start:
        return None
    seats, load = int(start["seats"]), _number(start["load"])
    if not seats or not 0 <= load <= 100:
        return None
    count = seats * load / 100
    if count.denominator != 1:
        return None  # initial fractional passengers need an explicit rounding convention
    count = int(count)
    initial = count
    pos = start.end()
    steps = []
    for ordinal in _ORDINALS:
        stop = _STOP.match(value, pos)
        if not stop:
            break
        if stop["order"].lower() != ordinal:
            return None
        leave = _number(stop["leave"])
        if stop["percent"]:
            if not 0 <= leave <= 100:
                return None
            leave = count * leave / 100
            if stop["round"]:
                leave = leave.numerator // leave.denominator
        elif stop["round"]:
            return None
        if Fraction(leave).denominator != 1 or leave > count:
            return None
        leaving, joining = int(leave), int(stop["join"])
        new = count - leaving + joining
        if not 0 <= new <= seats:
            return None
        steps.append(f"{ordinal.capitalize()} stop: {count} − {leaving} + {joining} = **{new}** passengers.")
        count, pos = new, stop.end()
    if not steps:
        return None
    baggage = _BAGGAGE.match(value, pos)
    if baggage:
        pos = baggage.end()
    remaining = value[pos:].strip()
    # Recognise numbered or unnumbered complete questions in any order.
    remaining = re.sub(r"^answer the following:\s*", "", remaining, flags=re.I)
    requested, fuel = set(), None
    while remaining:
        remaining = re.sub(r"^\d{1,2}\.\s*", "", remaining)
        match = next(((i, re.match(p, remaining, re.I)) for i,p in enumerate(_QUESTIONS)
                      if re.match(p, remaining, re.I)), None)
        if match:
            index, found = match
            requested.add(index)
            remaining = remaining[found.end():].strip()
            continue
        found = _FUEL.match(remaining)
        if found and fuel is None:
            minutes = int(found["mins"] or 0)
            if minutes >= 60:
                return None
            fuel = (_number(found["rate"]), Fraction(int(found["hours"])) + Fraction(minutes,60))
            remaining = remaining[found.end():].strip()
            continue
        break
    if not (requested or fuel is not None) or not _TRAILER.fullmatch(remaining):
        return None
    if 2 in requested and not baggage:
        return None
    if "baggage allowance" in remaining.lower() and not baggage:
        return None
    lines = [f"Initial: {seats} × {format_result(load)}% = **{initial} passengers**.", *steps]
    if 1 in requested:
        lines.append(f"Final load factor: {count} ÷ {seats} × 100 = **{_decimal(Fraction(count * 100, seats))}%**.")
    if 2 in requested:
        kg = _number(baggage["kg"])
        lines.append(f"Baggage allowance: {count} × {format_result(kg)} kg = **{format_result(count * kg)} kg**.")
        lines.append("Allowance is a permitted amount, not the measured weight of the bags.")
    if 3 in requested:
        lines.append(f"Empty seats: {seats} − {count} = **{seats-count}**.")
    if fuel is not None:
        rate, hours = fuel
        lines.append(f"Fuel burned: {format_result(rate)} kg/h × {float(hours):.10g} h = **{format_result(rate*hours)} kg** (using the stated constant rate).")
    return "\n".join(lines)


_ITEMS = r"(?:apples|oranges|pears|bananas|books|bottles|coins|pencils|pens|tickets|boxes|balls|sweets|biscuits)"
_OWN = re.compile(rf"i (?:currently )?have ({_COUNT}) ({_ITEMS})", re.I)
_QUESTION = re.compile(rf"how many ({_ITEMS}) do i have left(?: now)?", re.I)
_TRANSFER = re.compile(
    rf"i (?:just )?(?:(?:gave|sold) [a-z][a-z -]{{0,30}} |(?:lost|used|ate|gave away|sold) |(?:bought|found|received|got) )"
    rf"({_COUNT})(?: (of them|of those|{_ITEMS}))?", re.I)
_ADD = re.compile(r"i (?:just )?(?:bought|found|received|got)\b", re.I)


def inventory_question(text, history):
    """Compute a simple count from a contiguous sequence of own user statements.

    No AI guesses or separate state. The caller must supply only authorised
    recent messages for this user/channel; assistant outputs are never evidence.
    """
    query = _QUESTION.fullmatch(plain(text).rstrip(".!?").strip())
    if not query:
        return None
    item = query[1].lower()
    deltas = []
    for msg in reversed(history):
        if msg["role"] != "user":
            continue
        statement = plain(msg["content"]).rstrip(".!?").strip()
        own = _OWN.fullmatch(statement)
        if own and own[2].lower() == item:
            count = int(own[1])
            for delta in reversed(deltas):
                count += delta
                if not 0 <= count <= 9999999:
                    return None
            terms = " ".join(f"{'+' if d >= 0 else '−'} {abs(d)}" for d in reversed(deltas))
            return f"Based on what you told me: {own[1]} {terms} = **{count} {item}**." if terms else f"You said you have **{count} {item}**."
        move = _TRANSFER.fullmatch(statement)
        if not move or (move[2] and move[2].lower() not in {"of them","of those",item}):
            # Do not skip changed topics, retractions or ambiguous statements.
            return None
        # An objectless transfer is ambiguous, even with a known start.
        if not move[2]:
            return None
        deltas.append(int(move[1]) * (1 if _ADD.match(statement) else -1))
    return None
