"""Natural-language conversation repair, private memory review and style controls."""
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from adaptive import safe_memory
from brain import plain


def normalized(text):
    value=plain(text).replace("’","'").strip(" .!?")
    return re.sub(r"^(?:please |can you |could you |would you )", "", value, flags=re.I)


def retry_request(text):
    """Explicit reconsideration rather than another vague apology."""
    value=normalized(text).casefold()
    if re.search(r"\b(?:re[- ]?read|revisit|reconsider|review) (?:the |my |your )?(?:original|previous|last) (?:question|answer)\b", value) and re.search(r"\b(?:mistake|error|recalculate|correct|again|reconsider)\b", value):
        return True
    return bool(re.fullmatch(
        r"(?:try again|have another go|answer (?:that|it|my question) again|"
        r"rethink (?:that|it|your answer)|reconsider (?:that|it|your answer)|"
        r"double[- ]check your (?:answer|working|maths?|calculations?)|check your (?:answer|working|maths?|calculations?)(?: again)?|"
        r"(?:that(?:'s| is| was) (?:wrong|incorrect)|you got it wrong)[, ]+(?:please )?try again)(?: please)?", value))


def style_request(text):
    """Explicit fixed preferences only. Never infer consent to insults."""
    value=normalized(text).casefold()
    value=re.sub(r"^(?:from now on[, ]+|always )", "", value)
    patterns=(
        ("mode","concise",r"(?:keep|make) (?:your|my|our) (?:replies|answers) (?:short|brief|concise)(?: from now on)?"),
        ("mode","technical",r"(?:use|give me) (?:technical|straightforward) (?:answers|replies)(?: from now on)?"),
        ("mode","supportive",r"(?:be|stay) supportive(?: from now on)?"),
        ("mode","auto",r"(?:go back to|use) your normal (?:style|personality)(?: from now on)?"),
        ("banter","no",r"(?:stop (?:roasting|teasing) me|don't (?:roast|tease) me) (?:anymore|from now on)"),
        ("banter","no",r"(?:stop calling me daddy|don't call me daddy|no more okay,? daddy|stop flirting(?: with me)?|don't flirt with me|no more flirting|stop (?:the )?sign[ -]?offs)(?: please)?"),
        ("banter","yes",r"you can (?:(?:roast|tease) me again|(?:flirt with me|use the sign[ -]?offs)(?: again)?)"),
        ("communication_style","Detailed explanations when requested",r"(?:give me|use) more detailed (?:answers|explanations)(?: from now on)?"),
        ("communication_style","Plain language, explain jargon",r"(?:use plain (?:english|language)|explain things in simple terms)(?: from now on)?"),
    )
    for field,setting,pattern in patterns:
        if re.fullmatch(pattern,value):
            return field,setting
    return None


def review_request(text):
    value=normalized(text)
    low=value.casefold()
    if low in ("show me my memories","show my saved memories","show me what you remember about me",
               "what have you saved about me","what do you have saved about me","send me my memories","list my saved memories"):
        return "all",""
    match=re.fullmatch(r"(?:what did we (?:talk|chat|speak) about|what did i (?:say|tell you)) (today|yesterday)",low)
    if match:
        return "day",match[1]
    match=re.fullmatch(r"(?:what did i tell you about|what do you remember me saying about|recall what i said about|find my past messages about) (.{3,100})",value,re.I)
    if match and safe_memory(match[1]):
        return "topic",match[1]
    return None


def day_bounds(which, now=None):
    tz=ZoneInfo("Europe/London")
    now=datetime.now(tz) if now is None else now.astimezone(tz)
    target=now.date()-timedelta(days=which=="yesterday")
    start=datetime.combine(target,datetime.min.time(),tz)
    end=datetime.combine(target+timedelta(days=1),datetime.min.time(),tz)
    return tuple(x.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") for x in (start,end))


def friendship_retraction(text):
    value=normalized(text)
    match=re.fullmatch(r"([A-Za-z][A-Za-z0-9_-]{0,29}) (?:is no longer|isn't|is not) my friend(?: anymore)?",value,re.I)
    return "friend "+match[1].casefold() if match and safe_memory(value) else None


def explicit_research(text):
    """Return (matched, query). Only clean public queries go to external providers."""
    from research import clean_query
    from chat_policy import followup
    value=normalized(text)
    match=re.fullmatch(r"(?:research|look up|search for|fact[- ]check|find reliable sources (?:on|about))\s+(.+)",value,re.I)
    if not match:
        return False,None
    query=clean_query(match[1])
    if (not query or not safe_memory(query) or followup(query)
        or re.search(r"\b(?:me|my|mine|our|us|we|i|you|your|their|his|her|he|she|they|them|this|that|it|these|those)\b",query,re.I)
        or re.search(r"<[@#]|@\w+|\b(?:build|make|construct|assemble|weapon|missile|explosive)\b",query,re.I)):
        return True,None
    return True,query


def repeated_stock_phrases(replies):
    """Avoid habitual filler in casual chat without banning substantive words."""
    stock=("innit","bloody hell","for fuck's sake","to be fair")
    return tuple(p for p in stock if sum(bool(re.search(r"(?i)(?<!\w)"+re.escape(p)+r"(?!\w)",r))
                                         for r in replies[-3:])>=2)


def generation_room(system,latest,context,requested):
    """Conservative UTF-8 estimate shared with the client history budget."""
    from ollama_client import message_cost
    cost=lambda value:message_cost({"content":value})
    room=context-96-cost(system)-cost(latest)
    return min(requested,room) if min(requested,room)>=64 else 0


