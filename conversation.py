"""Small, deterministic conversation repair and grounded runtime identity."""
import re
from brain import plain, referential_followup

# Fixed, non-sensitive filler vocabulary only, not arbitrary instructions.
FILLERS = ("innit", "bloody hell", "for fuck's sake", "mate", "proper", "to be fair")
PHRASE = "|".join(re.escape(p) for p in FILLERS)
_MODEL_TOPIC = re.compile(r"\b(?:nemotron|ollama|ai model|language model|llama|qwen|model (?:are|do|powers))\b", re.I)
_FRUSTRATION = re.compile(r"\b(?:you (?:still )?(?:don['’]?t|didn['’]?t|do not|did not) (?:understand|listen|answer|get (?:it|what i mean))|"
                          r"you (?:still )?(?:missed|misunderstood|ignored) (?:my|the|what)|"
                          r"you(?:['’]re| are) (?:not listening|missing the point)|"
                          r"(?:that|this) (?:isn['’]?t|wasn['’]?t|is not|was not) what i (?:asked|meant))\b",re.I)

def phrase_request(text):
    """Explicit stop/allow controls with optional cheeky vocative."""
    value = plain(text).casefold().replace("’","'").strip()
    suffix = r"(?:[, ]+(?:please|you (?:absolute )?(?:muppet|melon|idiot|toaster|prick)))?[.!?]*"
    match = re.fullmatch(r"(?:please )?(?:stop (?:saying|using)|don'?t (?:say|use)|no more) ['\"]?("+PHRASE+r")['\"]?"+suffix,value)
    if match:
        return match[1], True
    match = re.fullmatch(r"(?:please )?(?:don'?t) ("+PHRASE+r") me"+suffix,value)
    if match:
        return match[1], True
    match = re.fullmatch(r"(?:please )?(?:you can|feel free to|start to) (?:say|use) ['\"]?("+PHRASE+r")['\"]?(?: again)?"+suffix,value)
    return (match[1],False) if match else None

def frustration_feedback(text):
    return bool(_FRUSTRATION.search(plain(text)))

def runtime_reply(text, model, context, prior_user=()):
    """Use the actual configured model label, not guessed benchmark specs."""
    value = plain(text).casefold().rstrip("?! .")
    family = model.split(":")[0].split("/")[-1]
    if re.fullmatch(r"(?:what(?:'s| is) (?:your|the) (?:ai |language )?model|(?:what|which) (?:ai |language )?model (?:are you (?:running|using)|do you (?:use|run)|powers you)|what (?:ai|model) are you|what powers you|which model are you|what(?:'s| is) your context(?: window)?|how many tokens (?:can you handle|is your context))",value):
        return f"I'm configured to use {model} through Ollama, with a {context}-token context window. Dodgy Dave is the Discord bot built around that model."
    if family.startswith("nemotron") and re.fullmatch(r"(?:nemotron|what(?:'s| is) (?:the )?nemotron(?: model)?|tell me about nemotron)",value):
        return f"Nemotron is NVIDIA's AI model family. I'm configured to use {model} through Ollama. The Discord bot handles my personality, tools and saved memories separately."
    # Only resolve this comparison when the immediate subject was actually the model.
    if (prior_user and _MODEL_TOPIC.search(prior_user[-1]) and
            re.fullmatch(r"(?:why|how|what) (?:does (?:that|it) make|makes|are|is) (?:you|that|it) (?:different|special|better|worse)(?: (?:to|from|than|compared (?:to|with)) .+)?",value)):
        return (f"The difference isn't just {model}. I run through your own Ollama setup, "
                "with Dave's Discord personality, channel-scoped memory and tools such as the calculator. "
                "That makes me tailored to your server, not automatically smarter than other AI assistants.")
    return None

def suppress_fillers(text, blocked):
    """Remove only explicitly blocked filler tokens, leaving other content intact."""
    original = text
    for phrase in blocked:
        if phrase not in FILLERS:
            continue
        text = re.sub(r"(?i)(?<!\w)"+re.escape(phrase)+r"(?!\w)", "", text)
    if text == original:
        return original
    text = re.sub(r"(?m)^\s*[,!]+\s*", "", text)
    text = re.sub(r",\s*(?=[.!?])", "", text)
    text = re.sub(r" {2,}", " ", text)
    text = re.sub(r" +([,.!?])", r"\1", text).strip()
    if text and text[0].islower():
        text = text[0].upper()+text[1:]
    return text or "Got it."
