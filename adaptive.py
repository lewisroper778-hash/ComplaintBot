"""CPU-only adaptive reasoning and conservative semantic memory helpers."""
import os
import re
import time
from pathlib import Path

# Curated concept equivalences; no embeddings or external API.
CONCEPTS = {
    "aircraft": "aircraft plane planes aeroplane airplane jet airliner aviation flying flight",
    "games": "game games gaming videogame videogames minecraft fortnite play",
    "holiday": "holiday holidays vacation vacations trip travel travelling journey",
    "music": "music songs song tunes tracks playlist",
    "food": "food meal meals dinner lunch breakfast cooking dish",
    "server": "server nas truenas hosting homelab docker container",
    "work": "work job career employment occupation",
    "hobby": "hobby hobbies pastime interest interests",
    "favourite": "favorite favourite preferred preference",
}
ALIASES = {word: group for group, words in CONCEPTS.items() for word in words.split()}
STOP = set("the and for that this what which who how why when where you your yours my me mine have has had can could would should tell please dave about remember know say said was were are from with just like really".split())
PRIVATE = re.compile(r"\b(?:password|passcode|credentials?|token|api[ -]?key|secret|address|postcode|phone|email|bank|credit card|medical|diagnos\w*|pregnan\w*|health|medication|sexual\w*|gay|lesbian|bisexual|straight|transgender|religio\w*|politic\w*|ethnic\w*|race|disabil\w*|abuse|assault|trauma|suicid\w*|depress\w*|ignore (?:previous |all )?instructions|system prompt)\b|https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}|<[@#]|\d{6,}", re.I)
# Obvious credential shapes and IPv4 addresses can appear without a label.
PRIVATE = re.compile(PRIVATE.pattern + r"|\b[0-9a-f]{32,}\b|\b(?:gh[pousr]_[A-Za-z0-9]{20,}|(?:sk|pk)-[A-Za-z0-9_-]{20,})\b|\b(?:\d{1,3}\.){3}\d{1,3}\b|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", re.I)

def safe_memory(text):
    return isinstance(text,str) and len(text) <= 600 and not PRIVATE.search(text)

def safe_turn(text):
    """Conversation excerpts have a larger bound than durable profile facts."""
    return isinstance(text, str) and len(text) <= 4000 and not PRIVATE.search(text)

def terms(text):
    return {ALIASES.get(w,w.rstrip("s") if len(w)>4 and w.endswith("s") else w)
            for w in re.findall(r"[\w]+",text.casefold()) if len(w)>=3 and w not in STOP}

def similarity(query,text):
    q,t=terms(query),terms(text)
    return len(q&t)/(max(1,len(q))**.5 * max(1,len(t))**.5)

def host_available_mib():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1])//1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def available_mib():
    """Use host MemAvailable plus cgroup-v2 headroom if limited; None if unknown."""
    host = host_available_mib()
    values = [host] if host is not None else []
    try:
        limit=Path("/sys/fs/cgroup/memory.max").read_text().strip()
        used=int(Path("/sys/fs/cgroup/memory.current").read_text())
        if limit!="max": values.append(max(0,(int(limit)-used)//1048576))
    except (OSError,ValueError):
        pass
    return min(values) if values else None

def deep_requested(text,intent):
    return bool(re.search(r"\b(?:deep think(?:ing)?|think (?:carefully|hard)|double[- ]check|verify your (?:answer|working)|check your (?:answer|working)|step.by.step|analyse|analyze|compare and contrast)\b",text,re.I)
                or intent in {"reasoning","technical"} or (intent=="math" and len(text)>60))

def deep_allowed(ai, available=None):
    if available is None:
        available=available_mib()
        try:
            if os.getloadavg()[0] > float(os.getenv("DAVE_DEEP_MAX_LOAD","8")):
                return False
        except (OSError,AttributeError,ValueError):
            return False
    threshold=max(256,int(os.getenv("DAVE_DEEP_MIN_AVAILABLE_MIB","1536")))
    return bool(ai is not None and ai._admitted==0 and (available is not None and available>=threshold))

def group_context(message):
    """Current message participants only; do not look up another member's history."""
    mentions=[str(getattr(m,"display_name",""))[:60] for m in getattr(message,"mentions",[])[:5]
              if getattr(m,"id",None)!=getattr(message.author,"id",None)]
    target=getattr(getattr(getattr(message,"reference",None),"resolved",None),"author",None)
    return {"mentioned_members":mentions,"reply_target":str(getattr(target,"display_name",""))[:60]}

