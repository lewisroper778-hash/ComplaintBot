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



def discord_chunks(text, limit=1900):
    """Lossless split at paragraph, sentence or word boundaries (UTF-16 safe)."""
    limit = max(120, min(1900, int(limit)))
    chunks = []
    while text:
        size = 0
        end = 0
        for char in text:
            units = 2 if ord(char) > 0xFFFF else 1
            if size + units > limit:
                break
            size += units
            end += 1
        if end == len(text):
            chunks.append(text)
            break
        prefix = text[:end]
        # Preserve original whitespace rather than deleting content.
        cut = end
        for pattern in (r"\n\n", r"[.!?]\s+", r"\s+"):
            choices = [m.end() for m in re.finditer(pattern, prefix)
                       if m.end() >= end // 2]
            if choices:
                cut = choices[-1]
                break
        chunks.append(text[:cut])
        text = text[cut:]
    return chunks


def discord_code_chunks(text, limit=1900):
    """Keep Markdown code fences balanced when splitting long Discord replies."""
    if "```" not in text:
        return discord_chunks(text, limit)
    limit = max(120, min(1900, int(limit)))
    # Reserve room for a closing and a reopened fence. Preserve code line whitespace.
    raw = discord_chunks(text, limit - 32)
    result = []
    language = None
    for part in raw:
        prefix = "" if language is None else "```" + language + "\n"
        for match in re.finditer(r"```([^\n`]*)", part):
            if language is None:
                candidate = match.group(1).strip()
                language = candidate if re.fullmatch(r"[A-Za-z0-9_+-]{0,15}", candidate) else ""
            else:
                language = None
        result.append(prefix + part + ("\n```" if language is not None else ""))
    return result


def repeated_tail(text):
    """Detect a 3x repeated tail phrase, including punctuation variations."""
    matches = list(re.finditer(r"\w+", text.casefold()))
    tokens = [m.group() for m in matches]
    for width in range(4, min(30, len(tokens) // 3) + 1):
        if tokens[-width:] == tokens[-2*width:-width] == tokens[-3*width:-2*width]:
            cut = matches[-2*width].start()
            return text[:cut].rstrip()
    return None


def join_continuation(first, second):
    """Remove a bounded exact textual overlap at the continuation seam."""
    a, b = first.rstrip(), second.lstrip()
    if len(a) >= 24 and b.casefold().startswith(a.casefold()):
        return a + b[len(a):]
    if not b:
        return a
    for n in range(min(400, len(a), len(b)), 11, -1):
        if a[-n:].casefold() == b[:n].casefold():
            if (n == len(b) or b[n].isspace() or not b[n].isalnum()):
                return a + b[n:]
    if a.endswith(("-", "—")) or b.startswith((".", ",", "!", "?", ";", ":")):
        return a + b
    return a + " " + b


# Only convert math-delimited expressions, leaving currency and code untouched.
_MATH_SPAN = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<!\$)\$([^\n$]+?)\$(?!\$)", re.S)
_CODE_SPAN = re.compile(r"(```[\s\S]*?```|`[^\n`]*`)")


def discord_math(text):
    """Render common LaTeX arithmetic as readable Discord text, not code."""
    def render(match):
        value = next(g for g in match.groups() if g is not None)
        if not re.search(r"\\[A-Za-z]+|[=+*/^×÷]|\d\s*[-%]|\bO\([^()\n]+\)|^[a-zA-Z]$", value):
            return match.group(0)  # e.g. currency, not an equation
        for _ in range(4):
            value = re.sub(r"\\(?:text|mathrm|mathbf)\{([^{}]*)\}", r"\1", value)
            value = re.sub(r"\\(?:d?frac|tfrac)\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", value)
            value = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", value)
        substitutions = {"times":"×", "cdot":"×", "div":"÷", "approx":"≈",
                         "leq":"≤", "geq":"≥", "neq":"≠", "pm":"±",
                         "lfloor":"⌊", "rfloor":"⌋", "lceil":"⌈", "rceil":"⌉",
                         "left":"", "right":"", "quad":" ", "qquad":" ", "log":"log", "ln":"ln"}
        value = re.sub(r"\\([A-Za-z]+)", lambda m: substitutions.get(m[1], m[0]), value)
        return value.replace(r"\%", "%").replace(r"\,", " ").replace(r"\ ", " ")
    return "".join(part if i % 2 else _MATH_SPAN.sub(render, part)
                   for i, part in enumerate(_CODE_SPAN.split(text)))
