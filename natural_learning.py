"""Bounded helpers for conversational control and context selection."""
import re
from brain import plain
from adaptive import safe_memory

def memory_control(text):
    v = plain(text).strip(" .!?").casefold()
    v = re.sub(r"^(?:please |can you |could you )", "", v)
    if v in ("forget everything about me", "delete all my memories", "forget all my memories"):
        return "confirm", ""
    if v in ("confirm forget everything about me", "confirm delete all my memories"):
        return "forget_all", ""
    if v in ("stop remembering me", "stop saving my memories", "turn off my memory"):
        return "off", ""
    if v in ("start remembering me", "remember me again", "turn on my memory"):
        return "on", ""
    m = re.fullmatch(r"(?:forget|delete|remove) (?:my )?(?:saved )?(?:note|event)(?: about|:)? (.{1,80})", v)
    if m and safe_memory(m[1]):
        return "note", m[1].strip()
    if v in ("forget that", "forget what i just said", "forget my last message"):
        return "last", ""
    return None

def learning_feedback(text):
    # Only explicit evaluation, never infer that silence means correctness.
    v = plain(text).strip(" .!?").casefold()
    if re.fullmatch(r"(?:yes[, ]+)?(?:that(?:'s| is| was) (?:correct|right|a good explanation|exactly what i meant)|you got it right|that explanation helped)", v):
        return "positive"
    if re.fullmatch(r"(?:no[, ]+)?(?:that(?:'s| is| was) (?:wrong|incorrect|not what i meant)|you got it wrong|you misunderstood me)", v):
        return "negative"
    return None

def compact_context(data, encode, system, query, context, budget):
    """Drop optional context before dropping the immediate referent."""
    from ollama_client import message_cost
    def cost():
        return sum(message_cost({"content":s}) for s in (system, "Context data: "+encode()+"\nMessage: "+query)) + budget + 96
    for field in ("recent_topics", "prior_user_messages", "relevant_user_saved_events", "successful_explanations", "profile", "participants"):
        if cost() <= context:
            break
        if field in data:
            data[field] = {} if isinstance(data[field], dict) else []
    for field in ("retry_previous_answer_unverified", "previous_answer_to_revise_unverified", "previous_question_unverified", "reply_to_unverified"):
        if cost() <= context:
            break
        if data.get(field):
            data[field] = data[field][:160]
    return data


def research_cache_key(query):
    """Only stable definition/explanation questions; never cache live or high-stakes questions."""
    from research import clean_query, CURRENT, _SOURCE_REQUEST
    value=clean_query(query)
    if not value or not safe_memory(value) or CURRENT.search(value) or _SOURCE_REQUEST.search(value):
        return None
    if not re.match(r"^(?:what (?:is|are)|how does|why does)\b",value,re.I):
        return None
    if re.search(r"\b(?:price|cost|weather|news|stock|law|legal|medical|medicine|health|dose|injury|safety|security|president|prime minister|war|election|version|release|flight status|schedule)\b",value,re.I):
        return None
    return value.casefold().rstrip("?! .")

def sourced_receipt(answer):
    if not isinstance(answer,str) or len(answer)>6000:
        return False
    body,sep,tail=answer.rpartition("\n\nSources:\n")
    return bool(body and sep and tail and all(re.fullmatch(r"\[\d+\] [^\n<>]+: <https://[^<>\s]+>", line) for line in tail.splitlines()))


def friendship_statement(text):
    """A first-person, explicit ordinary friendship claim; never derive others' relationships."""
    from personality import context_mode
    value=plain(text).strip(" .!")
    if context_mode(value)!="ordinary" or not safe_memory(value):
        return None
    value=re.sub(r"^(?:please )?remember(?: that)?[:, ]+","",value,flags=re.I)
    m=re.fullmatch(r"(?:my friend is ([A-Za-z][A-Za-z0-9_-]{0,29})|([A-Za-z][A-Za-z0-9_-]{0,29}) is (?:a friend of mine|my friend))",value,re.I)
    if not m:
        return None
    name=m[1] or m[2]
    if name.casefold() in {"you","dave","dodgy","he","she","they","someone","nobody","everyone"}:
        return None
    return "friend "+name.casefold(), "You described "+name+" as your friend."

