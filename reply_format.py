"""Preserve complete sentences, status notices and verified source links."""
import re

LENGTH_NOTICE = "*(Reply reached my length limit.)*"
TRUNCATED_NOTICE = "*(Shortened to fit Discord.)*"


def complete_prefix(text, limit):
    """Prefer the last full sentence/newline; otherwise cut at a word."""
    text = text.strip()
    if len(text) <= limit:
        return text
    prefix = text[:max(0, limit - 1)]
    ends = list(re.finditer(r"[.!?](?=\s|$)|\n", prefix))
    if ends and ends[-1].end() >= len(prefix) // 2:
        return prefix[:ends[-1].end()].rstrip()
    if " " in prefix:
        prefix = prefix.rsplit(" ", 1)[0]
    return prefix.rstrip() + "…"


def finish_generation(text):
    """Remove the incomplete trailing sentence when Ollama reports token exhaustion."""
    text = text.strip()
    ends = list(re.finditer(r"[.!?](?=\s|$)|\n", text))
    if ends:
        text = text[:ends[-1].end()].rstrip()
    elif not text.endswith("…"):
        text += "…"
    return text + "\n\n" + LENGTH_NOTICE


def format_reply(text, limit, suffix=""):
    """Reserve space for a source suffix and truncation notice; never split a link."""
    # Discord caps standard message length at 2000; leave headroom for Unicode.
    limit = max(120, min(1900, int(limit)))
    # Explicit suffix is already bounded by its builder. Do not truncate a URL.
    if len(suffix) >= limit - 60:
        suffix = ""
    notice = ""
    if text.endswith(LENGTH_NOTICE):
        text = text[:-len(LENGTH_NOTICE)].rstrip()
        notice = LENGTH_NOTICE
    reserved = len(suffix) + (len(notice) + 2 if notice else 0)
    if len(text) + reserved > limit:
        notice = notice or TRUNCATED_NOTICE
        reserved = len(suffix) + len(notice) + 2
        text = complete_prefix(text, max(1, limit - reserved))
    return text + ("\n\n" + notice if notice else "") + suffix
