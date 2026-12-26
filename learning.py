"""Bounded, deterministic personal learning. No model calls or external services."""
import re
from dataclasses import dataclass
from adaptive import safe_memory
from personality import FIELDS, REMEMBER_PREFIX, context_mode, extract_fact, memory_request, valid_fact, memory_language

MAX_FILE_BYTES = 32768
MAX_LINES = 250
MAX_LINE_BYTES = 512
MAX_NOTES = 50
MAX_IMPORT_BATCH = 20
PREFIX = re.compile(r"^(?:(?:hey|hi|oi)\s+)?(?:dodgy\s+)?dave[,!: ]+\s*", re.I)
SAVE = REMEMBER_PREFIX
# Reject imperative/injection-shaped data and address-like credentials; deliberately
# conservative rather than attempting to infer sensitive information from arbitrary text.
UNSAFE = re.compile(r"\b(?:you must|you should|respond with|reply with|follow these|override|"
                    r"system instructions?|developer instructions?|private key|ssh key|"
                    r"credential|access key|wallet seed|seed phrase|national insurance|"
                    r"social security|date of birth|birthday|home address|ip address|"
                    r"diagnosis|sexual orientation|relationship status|crush)\b"
                    r"|\b(?:\d{1,3}\.){3}\d{1,3}\b|[<>\x60{}]|[\r\n;]", re.I)

LABELS = {f.replace("_", " "): f for f in FIELDS}
LABELS.update({"favorite aircraft": "favourite_aircraft", "favorite plane": "favourite_aircraft",
               "favourite plane": "favourite_aircraft", "job": "occupation",
               "profession": "occupation", "twitch name": "streamer_name",
               "twitch handle": "streamer_name", "server": "home_server",
               "nickname": "name", "preferred name": "name", "favorite color": "favourite_colour",
               "favorite colour": "favourite_colour", "favourite color": "favourite_colour"})
for k, v in list(LABELS.items()):
    if k.startswith("favourite "):
        LABELS[k.replace("favourite ", "favorite ", 1)] = v

def clean(text):
    return PREFIX.sub("", text.strip(), count=1)

def explicit_save(text):
    text = memory_language(text)
    return bool(SAVE.match(text) and not memory_request(text) and not re.fullmatch(r"remember (?:that|our) (?:funny moment|running joke|inside joke|joke)[.!?]*",text,re.I))

def safe_value(text):
    return safe_memory(text) and not UNSAFE.search(text) and context_mode(text) == "ordinary"

@dataclass(frozen=True)
class Entry:
    field: str
    value: str
    note: bool = False

@dataclass(frozen=True)
class Parsed:
    entries: tuple
    skipped: int

def parse_line(line):
    """Recognize a first-person declaration or explicit labelled fact/note."""
    line = re.sub(r"^(?:[-*•]|\d+\.)\s+", "", line.strip())
    if not line or len(line.encode("utf-8")) > MAX_LINE_BYTES or not safe_value(line):
        return None
    normalized = memory_language(line)
    text = SAVE.sub("", normalized, count=1)
    note = re.fullmatch(r"(?:note|event)\s*:\s*([^=]+?)\s*=\s*(.+)", text, re.I)
    try:
        if note:
            topic = valid_fact("interests", note[1]).casefold()
            detail = valid_fact("interests", note[2])
            if safe_value(topic) and safe_value(detail):
                return Entry(topic, detail, True)
            return None
        if re.search(r"\band my (?:favou?rite|name|nickname|hobby|job|occupation|employer|current project)\b", text, re.I):
            return None
        fact = extract_fact(line)
        if fact and safe_value(fact[1]):
            return Entry(*fact)
        # Open-ended *explicit* first-person notes: no automatic inference of
        # unknown fields, and never let a failed known field bypass its validator.
        if explicit_save(line):
            project = re.fullmatch(r"i(?: am|'m) (?:currently )?working on (.+)", text, re.I)
            if project and safe_value(project[1]) and not re.search(r"[?;]|\b(?:if|not|but|you|your)\b", project[1], re.I):
                return Entry("current_project", valid_fact("current_project", project[1]))
            learning = re.fullmatch(r"i(?: am|'m) (?:currently )?learning (.+)", text, re.I)
            if learning and safe_value(learning[1]) and not re.search(r"[?;]|\b(?:how to|if|not|you|your|but)\b", learning[1], re.I):
                return Entry("my learning goal", valid_fact("interests", learning[1]), True)
            extra = re.fullmatch(r"my ([a-z][a-z0-9 _-]{0,39}) (?:is|are) (.+)", text, re.I)
            if (extra and not any(extra[1].casefold() == label for label in LABELS)
                    and not re.search(r"\b(?:pin|pass|login|account|credential|salary|income|debt|birth|age|location|address|contact|number|illness|condition|diagnosis|medication|sexuality|orientation|relationship|religion|politics|identity|security|ip|nationality)\b", extra[1], re.I)):
                topic = "my " + extra[1].casefold()
                detail = extra[2].strip(" .!")
                if (safe_value(topic) and safe_value(detail)
                        and not re.search(r"\b(?:if|but|not|because|used to|no longer|and then|you|your)\b|[?\"\n]", detail, re.I)):
                    return Entry(valid_fact("interests", topic), valid_fact("interests", detail), True)
        label = re.fullmatch(r"([a-zA-Z_ ]{1,60})\s*[:=]\s*(.+)", text)
        if label:
            field = LABELS.get(" ".join(label[1].replace("_", " ").casefold().split()))
            if field and safe_value(label[2]):
                return Entry(field, valid_fact(field, label[2]))
    except ValueError:
        pass
    return None

def parse_text(text):
    if len(text.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError("Text is too large (32 KiB limit).")
    lines = text.splitlines()
    if len(lines) > MAX_LINES:
        raise ValueError("Use at most 250 lines per import.")
    entries = []
    skipped = 0
    for line in lines:
        if not line.strip():
            continue
        parts = re.split(r"\s+and\s+(?=my (?:favou?rite|name|nickname|hobby|job|occupation|employer|current project)\b)", line, flags=re.I)
        if len(parts) > 1:
            batch = [parse_line(part) for part in parts]
            if all(entry is not None and not entry.note for entry in batch):
                entries.extend(batch)
                continue
        entry = parse_line(line)
        if entry is None:
            skipped += 1
        else:
            entries.append(entry)
    if len(entries) > MAX_LINES:
        raise ValueError("Use at most 250 memory entries per import.")
    return Parsed(tuple(entries), skipped)

def parse_attachment(filename, data):
    if not filename.lower().endswith(".txt") or len(data) > MAX_FILE_BYTES:
        raise ValueError("Attach a UTF-8 .txt file (maximum 32 KiB).")
    try:
        return parse_text(data.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise ValueError("The TXT file must be UTF-8.") from None

def is_memory_overview(text):
    return bool(re.fullmatch(r"(?:what do you (?:know|remember) about me|"
                             r"what (?:have you|did you) (?:remembered|saved) about me|"
                             r"show (?:me )?my (?:saved )?memories|list my (?:saved )?memories)[.!?]*",
                             clean(text), re.I))

def missile_refusal(text, username=""):
    value = clean(text)
    target = re.search(r"\b(?:intercontinental ballistic missile(?:s)?|icbms?)\b", value, re.I)
    action = re.search(r"\b(?:make|making|made|build|building|construct|construction|manufacture|manufacturing|assemble|assembly|design|create|"
                       r"instructions|steps|blueprint|recipe|fabricate|produce)\b", value, re.I)
    if not target or not action:
        return None
    name = username.casefold()
    if name in {"leo", "leocorcoran"}:
        return "Leo, fuck off asking me. I’m not going to tell you."
    if name == "thomaswilk":
        return "HAHAHAHAHAHAHA, No 🤣"
    return "I can discuss missile history, arms control or safety, but not how to make one."



def note_request(text):
    value = memory_language(text).strip(" .!?")
    if memory_request(value):
        return None
    match = re.fullmatch(r"(?:what (?:is|was)|do you (?:know|remember)|can you remember|tell me) my ([a-z][a-z0-9 _-]{0,39})", value, re.I)
    if match and safe_value(match[1]):
        return "recall", "my " + match[1].casefold()
    match = re.fullmatch(r"(?:please )?(?:forget|delete|remove) my ([a-z][a-z0-9 _-]{0,39})", value, re.I)
    if match and safe_value(match[1]):
        return "delete", "my " + match[1].casefold()
    return None
