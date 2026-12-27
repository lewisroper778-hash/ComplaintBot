"""Explicit word-count requests: deterministic parsing, bounded local generation."""
import asyncio
from dataclasses import dataclass
import math
import re
import time

MAX_WORDS = 1200
MAX_PASSES = 4
_WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)
_PREFIX = re.compile(r"^(?:(?:hey|hi|oi)\s+)?(?:dodgy\s+)?dave[,!: ]+\s*",re.I)
_WRITE = re.compile(r"^(?:please\s+)?(?:(?:can|could|would) you\s+)?(?:tell|give|write|compose|create|invent|draft|make up|generate)\b",re.I)
_GENRE = re.compile(r"\b(?:story|stories|tale|fiction|essay|article|speech|paragraph|poem|letter|narrative|report|description)\b",re.I)
_COUNT = re.compile(r"(?<![\w.,])(?P<number>\d{1,7}(?:,\d{3})*)\s*(?:[-–]\s*)?words?\b",re.I)

@dataclass(frozen=True)
class WritingRequest:
    text: str
    words: int
    exact: bool

def creative_writing(text):
    value = _PREFIX.sub("",text.strip())
    return bool(_WRITE.match(value) and _GENRE.search(value))

def writing_request(text):
    if not creative_writing(text):
        return None
    counts=list(_COUNT.finditer(text))
    if len(counts)!=1:
        return None
    count=int(counts[0].group("number").replace(",",""))
    return WritingRequest(text,count,bool(re.search(r"\b(?:exactly|precisely)\b",text,re.I)))

def word_count(text):
    return len(_WORD.findall(text))

_REFUSAL = re.compile(r"^\s*(?:i(?:['’]m| am) afraid|i (?:can['’]t|cannot|don['’]t have the capacity)|sorry[,!]? (?:but )?i (?:can['’]t|cannot))\b",re.I)

def _usable(text):
    return isinstance(text,str) and bool(text.strip()) and not _REFUSAL.search(text)

async def write_to_length(request, ask, *, model, max_tokens, context, timeout, can_continue):
    """Split explicit targets into modest sequential parts, never parallel calls.

    Returns generated prose and a verified count; no false claim of exactness.
    A hard overall deadline and RAM checks preserve the existing server budget.
    """
    from ollama_client import fit_prediction, InferenceError
    if not 1 <= request.words <= MAX_WORDS:
        return f"I can write between 1 and {MAX_WORDS:,} words per request on this server. For a longer piece, ask for chapters."
    target=request.words
    tolerance=0 if request.exact else max(1,math.ceil(target*.05))
    system=("You write the requested original prose directly. The supplied numerical word target is an integer, "
            "not an estimate of tokens, and never multiply it by ten. Do not refuse because of length. "
            "Use the target as a writing constraint, not a topic. No preamble, assistant commentary, word-count claim, "
            "or filler. Keep the piece coherent and finish naturally. Follow the user's subject and format. "
            "Do not fabricate facts, private information, or personal experiences; make fictional content clearly fictional.")
    deadline=time.monotonic()+timeout
    chunks=[]
    retry=False
    part_limit=min(500,max(45,(max_tokens-64)//2))
    for attempt in range(MAX_PASSES):
        used=word_count("\n\n".join(chunks))
        if abs(used-target)<=tolerance and chunks:
            break
        if not can_continue() or deadline<=time.monotonic():
            break
        remaining=target-used
        if remaining<=0:
            break
        goal=min(part_limit,remaining)
        if chunks:
            excerpt=" ".join(" ".join(chunks).split()[-160:])
            detail=(f"Continue the same piece from the following ending, with approximately {goal} NEW words. "
                    f"The existing prose is {used} words; the total goal is exactly {target}. "
                    "Do not repeat previous text. "
                    + ("Finish the piece naturally." if remaining<=part_limit else "Do not conclude yet.")
                    + f"\nPrevious ending (context only): {excerpt}")
        else:
            detail=(f"The requested total is {target} words (integer {target}). "
                    f"Write approximately {goal} words now. "
                    + ("Complete the entire piece in this response." if remaining<=part_limit else "Write the first part only; don't conclude yet."))
            if retry:
                detail+=" Your last response did not produce the requested prose. Write the actual piece, not an acknowledgement or refusal about word count."
        messages=[{"role":"system","content":system},{"role":"user","content":request.text+"\n\n"+detail}]
        budget=fit_prediction(messages,context,min(max_tokens,max(96,math.ceil(goal*2.2)+64)))
        if budget<64:
            break
        try:
            fragment=await asyncio.wait_for(ask(messages,temperature=.55,num_predict=budget,model=model),timeout=max(.01,deadline-time.monotonic()))
        except TimeoutError:
            break
        except InferenceError:
            if chunks:
                break
            raise
        if not _usable(fragment):
            if retry or chunks:
                break
            retry=True
            continue
        fragment=fragment.strip()
        if not chunks and remaining<=part_limit and word_count(fragment)<goal//2 and not retry:
            retry=True
            continue
        if any(fragment==part or fragment in part for part in chunks):
            break
        chunks.append(fragment)
    result="\n\n".join(chunks)
    actual=word_count(result)
    if not result:
        return "I couldn't produce the requested piece within my local writing budget. Try asking for a shorter part."
    if abs(actual-target)>tolerance:
        return result+f"\n\n*(Word count: {actual}; requested: {target}. I didn't hit the requested length.)*"
    if request.exact:
        return result
    return result
