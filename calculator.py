"""Small, deterministic arithmetic engine. No eval, imports or user code."""
import ast
import base64
import binascii
import operator
import re
from fractions import Fraction


class CalculationError(ValueError):
    """Unsupported expression or arithmetic outside our limits."""


# Restrict syntax before parsing; only decimal numbers and arithmetic.
_EXPRESSION = re.compile(r"[0-9.()+*/% \t-]+", re.ASCII)
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod}


def calculate(expression):
    expression = expression.strip().replace("×", "*").replace("÷", "/").replace("−", "-")
    if len(expression) > 160 or not _EXPRESSION.fullmatch(expression):
        raise CalculationError("Use numbers, parentheses and +, -, *, /, % (remainder).")
    try:
        tree = ast.parse(expression, mode="eval")
    except (SyntaxError, ValueError, RecursionError):
        raise CalculationError("Invalid arithmetic expression.") from None
    if sum(1 for _ in ast.walk(tree)) > 64:
        raise CalculationError("Expression is too complex.")

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            literal = ast.get_source_segment(expression, node)
            if not literal or len(literal) > 20 or not re.fullmatch(r"[0-9.]+", literal):
                raise CalculationError("Number is too large or invalid.")
            value = Fraction(literal)
        elif isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
            value = visit(node.operand)
            if isinstance(node.op, ast.USub):
                value = -value
        elif isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            value = _OPS[type(node.op)](visit(node.left), visit(node.right))
        else:
            raise CalculationError("Unsupported operation. Powers and floor division are not supported.")
        if max(value.numerator.bit_length(), value.denominator.bit_length()) > 128:
            raise CalculationError("Result is too large.")
        return value

    try:
        return visit(tree.body)
    except ZeroDivisionError:
        raise CalculationError("You can't divide by zero.") from None


def format_result(value):
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value} (approximately {float(value):.10g})"


# Only solve fully recognised passenger-count problems; never ignore clauses.
_START = re.compile(
    r"(?:an?|the) (?:aircraft|plane|aeroplane|airplane) has (\d{1,7}) passengers\.\s*",
    re.I | re.ASCII,
)
_STOP = re.compile(
    r"at the (first|second|third|fourth|next) stop,? "
    r"(half (?:of )?the passengers|\d{1,7}(?: passengers)?) get off "
    r"and (\d{1,7})(?: passengers)? get on\.\s*",
    re.I | re.ASCII,
)
_END = re.compile(
    r"how many passengers (?:remain|are left)\??(?:\s*show your calculation briefly\.?)?",
    re.I,
)


def passenger_calculation(text):
    start = _START.match(text)
    if not start:
        return None
    passengers = int(start[1])
    remaining = text[start.end():]
    steps = []
    for ordinal in ("first", "second", "third", "fourth"):
        stop = _STOP.match(remaining)
        if not stop:
            break
        if stop[1].lower() not in (ordinal, "next"):
            return None
        leaving, joining = stop[2].lower(), int(stop[3])
        if leaving.startswith("half"):
            if passengers % 2:
                return None  # fractional passengers are ambiguous
            calculation = f"{passengers} ÷ 2 + {joining}"
            passengers = passengers // 2 + joining
        else:
            count = int(leaving.split()[0])
            if count > passengers:
                return None
            calculation = f"{passengers} - {count} + {joining}"
            passengers = passengers - count + joining
        steps.append(f"{ordinal.capitalize()} stop: {calculation} = {passengers}")
        remaining = remaining[stop.end():]
    if not steps or not _END.fullmatch(remaining):
        return None
    return "\n".join([*steps, f"**{passengers} passengers remain.**"])


_PERCENT_NUMBER = r"([+-]?(?:\d{1,12}(?:\.\d{1,6})?|\.\d{1,6}))"
_PERCENT = r"\s*(?:%|percent|per cent)"

def percentage_calculation(text):
    """Recognise complete percentage requests, leaving binary % as modulo."""
    n = _PERCENT_NUMBER
    patterns = [
        (n + _PERCENT + r"\s+of\s+" + n, "of"),
        (n + r"\s+is\s+what\s+(?:percent(?:age)?|per cent|%)\s+of\s+" + n, "ratio"),
        (r"what\s+(?:percent(?:age)?|per cent|%)\s+is\s+" + n + r"\s+of\s+" + n, "ratio"),
        (r"(increase|decrease)\s+" + n + r"\s+by\s+" + n + _PERCENT, "change"),
    ]
    for pattern, kind in patterns:
        match = re.fullmatch(pattern, text, re.I | re.ASCII)
        if not match:
            continue
        if kind == "change":
            direction, base, rate = match.groups()
            op = "+" if direction.lower() == "increase" else "-"
            return f"{base} * (1 {op} ({rate}) / 100)", ""
        a, b = match.groups()
        if kind == "ratio":
            return f"({a}) / ({b}) * 100", "%"
        return f"({a}) / 100 * ({b})", ""
    return None


def calculate_request(text):
    """Slash command arithmetic or one of the supported percentage forms."""
    candidate = re.sub(r"^(?:calculate|what is|what's|work out)\s+", "", text.strip(), flags=re.I)
    candidate = candidate.rstrip("?=").strip()
    percent = percentage_calculation(candidate)
    if percent:
        expression, unit = percent
        value = calculate(expression)
        if unit and value.denominator != 1:
            return f"{value}% (approximately {float(value):.10g}%)"
        return format_result(value) + unit
    return format_result(calculate(candidate))


def bat_ball_calculation(text):
    """Solve the full two-price relationship exactly, using the supplied amounts."""
    value = re.sub(r"\*\*|__", "", text).strip()
    match = re.fullmatch(
        r"(?:a |the )?bat and (?:a |the )?ball cost(?:s)? ([$£€])(\d{1,7}(?:\.\d{1,2})?)"
        r"(?: together| in total)?[.!]\s*(?:the |a )?bat costs? \1(\d{1,7}(?:\.\d{1,2})?)"
        r" more than (?:the |a )?ball[.!]\s*(?:how much (?:is|does) (?:the |a )?ball(?: cost)?|what (?:is|does) (?:the |a )?ball(?: cost)?)[?.!]*",
        value,re.I)
    if not match:
        return None
    currency,total,difference = match.groups()
    total,difference = Fraction(total), Fraction(difference)
    if difference > total:
        return "Those amounts are inconsistent: the higher price difference exceeds the total."
    ball = (total-difference)/2
    bat = ball+difference
    def money(amount):
        # Exact values to the cent/penny where possible; no binary float rounding.
        pennies = amount*100
        if pennies.denominator == 1:
            n = pennies.numerator
            return f"{currency}{n//100}.{n%100:02d}"
        return f"{currency}{float(amount):.3f}"
    ball_label = f"{int(ball*100)}p ({money(ball)})" if currency=="£" and 0 <= ball < 1 and (ball*100).denominator==1 else money(ball)
    return f"The ball costs **{ball_label}**. The bat costs **{money(bat)}**. Check: {money(bat)} + {money(ball)} = {money(total)}."


def chat_calculation(text):
    """Return a verified reply for supported standalone requests, else None."""
    text = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    result = bat_ball_calculation(text) or passenger_calculation(text)
    if result is not None:
        return result
    candidate = re.sub(r"^(?:calculate|what is|what's|work out)\s+", "", text, flags=re.I)
    candidate = candidate.rstrip("?=").strip()
    if percentage_calculation(candidate):
        try:
            return f"**{calculate_request(candidate)}**"
        except CalculationError as exc:
            return str(exc)
    normalized = candidate.replace("×", "*").replace("÷", "/").replace("−", "-")
    if not _EXPRESSION.fullmatch(normalized) or not re.search(r"[+*/%×÷-]", candidate):
        return None
    try:
        return f"`{candidate}` = **{format_result(calculate(candidate))}**"
    except CalculationError as exc:
        return str(exc)



# Match explicit conversion instructions, or a natural question with a
# byte sequence and a clear "in text" suffix. Never infer from ordinary maths.
_CONVERSION_START = r"(?:^|[,.!?]\s+|\b(?:dodgy\s+)?dave[,!: ]+)"
_CONVERSION_VERB = r"(?:(?:hey|hi|oi)\s+)?(?:dave[,!: ]+)?(?:please\s+)?(?:(?:can|could|would) you\s+)?"
def _conversion_pattern(encoding, separator=r"[\s:,.!?-]*"):
    return re.compile(
        _CONVERSION_START + _CONVERSION_VERB + r"(?:"
        r"(?:convert|translate)\s+(?:this\s+)?" + encoding + r"\s+(?:in)?to\s+(?:plain\s+)?text"
        r"|decode\s+(?:this\s+)?" + encoding + r"(?:\s+(?:in)?to\s+text)?"
        r"|" + encoding + r"\s+(?:in)?to\s+text"
        r")\b" + separator, re.I)

_BINARY_REQUEST = _conversion_pattern(r"binary")
_HEX_REQUEST = _conversion_pattern(r"(?:hexadecimal|hex)")
_BASE64_REQUEST = _conversion_pattern(r"base[ -]?64", r"[\s:,.!?]*")
_BASE64_ENCODE_REQUEST = re.compile(
    r"^" + _CONVERSION_VERB +
    r"(?:encode\s+(?:this\s+)?(?:text\s+)?(?:in|as|into|to)\s+base[ -]?64"
    r"|convert\s+(?:this\s+)?text\s+(?:in)?to\s+base[ -]?64"
    r"|text\s+to\s+base[ -]?64)\b\s*:?\s*", re.I)
BASE64_ENCODED_PREFIX = "Encoded Base64 (literal text):"
_NATURAL_BINARY = re.compile(
    _CONVERSION_START + _CONVERSION_VERB +
    r"(?:what(?:\s+is|'s)\s+|what\s+does\s+)([01][01\s]*?)\s+(?:say\s+)?(?:in|as)\s+(?:plain\s+)?text[?.!\s]*$", re.I)
DECODED_TEXT_PREFIX = "Decoded UTF-8 (literal text, not a verified statement):"

def _payload(text, pattern, natural=None):
    text = text.strip()
    match = pattern.search(text)
    if match:
        payload = text[match.end():].strip()
    elif natural and (match := natural.search(text)):
        payload = match.group(1).strip()
    else:
        return None
    if payload.startswith("```") and payload.endswith("```"):
        payload = re.sub(r"^```(?:binary|hexadecimal|hex|base64|text)?\s*", "", payload[:-3], flags=re.I).strip()
    elif payload.startswith("`") and payload.endswith("`"):
        payload = payload[1:-1].strip()
    return payload

def _decoded_text(data):
    try:
        decoded = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return "Those bytes are not valid UTF-8 text. Check the original encoding."
    # Escape code fences, backslashes and nonprintable characters, including
    # directional controls, so literal bytes cannot become Discord markup.
    literal = "".join(c if c.isprintable() and c not in "`\\" else
                      f"\\u{ord(c):04x}" if ord(c)<=0xffff else f"\\U{ord(c):08x}" for c in decoded)
    if len(literal.encode("utf-16-le")) // 2 > 1700:
        return "Decoded output is too long for one safe Discord message. Please send smaller byte groups."
    return DECODED_TEXT_PREFIX + "\n```text\n" + literal + "\n```"

def binary_to_text(text):
    """Matched binary conversion requests never fall through to AI."""
    payload = _payload(text, _BINARY_REQUEST, _NATURAL_BINARY)
    if payload is None:
        return None
    if len(payload)>2000:
        return "Binary input is too long. Send up to 2000 characters per request."
    groups = payload.split()
    if not groups or any(not re.fullmatch(r"[01]+",g) for g in groups):
        return "Send only binary digits, as eight-bit bytes separated by spaces or as one continuous bit string."
    if len(groups)==1:
        if len(groups[0])%8:
            return "The binary must contain complete eight-bit bytes."
        groups = [groups[0][i:i+8] for i in range(0,len(groups[0]),8)]
    elif any(len(g)!=8 for g in groups):
        return "Each separated binary group must contain exactly eight bits."
    return _decoded_text(bytes(int(g,2) for g in groups))

def hex_to_text(text):
    """Strict hexadecimal bytes, not hexadecimal arithmetic or colour codes."""
    payload = _payload(text, _HEX_REQUEST)
    if payload is None:
        return None
    if len(payload)>2000:
        return "Hex input is too long. Send up to 2000 characters per request."
    groups = payload.split()
    if not groups or any(not re.fullmatch(r"[0-9a-fA-F]+",g) for g in groups):
        return "Send only hexadecimal digits (0–9, A–F), in two-digit bytes or one continuous string."
    if (len(groups)==1 and len(groups[0])%2) or (len(groups)>1 and any(len(g)!=2 for g in groups)):
        return "Hexadecimal must contain complete two-digit bytes."
    return _decoded_text(bytes.fromhex("".join(groups)))


def _base64_bytes(payload):
    """Canonical standard or URL-safe Base64, with optional omitted padding."""
    value = "".join(payload.split())
    if (not value or not re.fullmatch(r"[A-Za-z0-9+/_-]+={0,2}",value)
            or (re.search(r"[-_]", value) and re.search(r"[+/]", value))):
        raise ValueError("invalid alphabet")
    urlsafe = bool(re.search(r"[-_]",value))
    alt = b"-_" if urlsafe else None
    try:
        # Accept omitted padding, but not partial, misplaced or excess padding.
        if "=" in value and len(value)%4:
            raise ValueError
        padded = value + "="*((-len(value))%4)
        decoded = base64.b64decode(padded,altchars=alt,validate=True)
        canonical = base64.b64encode(decoded,altchars=alt).decode("ascii")
        if value not in (canonical, canonical.rstrip("=")):
            raise ValueError
    except (binascii.Error, ValueError) as exc:
        raise ValueError("invalid padding or bytes") from exc
    return decoded

def base64_to_text(text):
    """Strict standard or URL-safe Base64; never execute the decoded bytes."""
    payload = _payload(text, _BASE64_REQUEST)
    if payload is None:
        return None
    if len(payload)>2000:
        return "Base64 input is too long. Send up to 2000 characters per request."
    try:
        return _decoded_text(_base64_bytes(payload))
    except ValueError:
        return "That is not valid Base64 text. Check the characters and padding."

def text_to_base64(text):
    """Encode plain UTF-8 text locally; no automatic execution or memory."""
    payload = _payload(text, _BASE64_ENCODE_REQUEST)
    if payload is None:
        return None
    if len(payload)>=2 and payload[0]==payload[-1] and payload[0] in "\"'":
        payload = payload[1:-1]
    if not payload:
        return "Please provide the text to encode in Base64."
    value = base64.b64encode(payload.encode("utf-8")).decode("ascii")
    if len(value)>1500:
        return "Text is too long for one Base64 message. Please send a shorter section."
    return BASE64_ENCODED_PREFIX + "\n```text\n" + value + "\n```"


def _readable_bytes(data):
    try:
        value = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return False
    return bool(value.strip() and all(c.isprintable() or c in "\r\n\t" for c in value)
                and any(c.isalnum() or ord(c)>127 for c in value))

def auto_decode_text(text):
    """Detect only a whole, high-confidence payload, never substrings in chat.

    Return (route, literal reply), or None for ordinary/ambiguous messages.
    Tagged code fences can explicitly select an encoding even for short data.
    """
    value = re.sub(r"^(?:(?:hey|hi|oi)\s+)?(?:dodgy\s+)?dave[,!: ]+",
                   "", text.strip(), flags=re.I).strip()
    if not value or len(value)>2000:
        return None
    fence = re.fullmatch(r"```(binary|bin|hexadecimal|hex|base64|b64)\s*\n([\s\S]+?)\n?```",value,re.I)
    if fence:
        kind = fence.group(1).lower()
        payload = fence.group(2).strip()
        if kind in {"binary","bin"}:
            return "automatic binary",binary_to_text("decode binary: "+payload)
        if kind in {"hexadecimal","hex"}:
            return "automatic hex",hex_to_text("decode hex: "+payload)
        return "automatic base64",base64_to_text("decode base64: "+payload)
    if value.startswith("```") and value.endswith("```"):
        value = value[3:-3].strip()
    elif value.startswith("`") and value.endswith("`"):
        value = value[1:-1].strip()
    groups = value.split()
    if not groups:
        return None
    # Binary is tested first; never reinterpret bits as hexadecimal or Base64.
    if (len(groups)>1 and all(re.fullmatch(r"[01]{8}",g) for g in groups)
            or len(groups)==1 and re.fullmatch(r"(?:[01]{8}){2,}",value)):
        return "automatic binary",binary_to_text("decode binary: "+value)
    # Spaced byte pairs are an unambiguous representation if the result is text;
    # contiguous hex needs a letter or a sufficiently long numeric run.
    is_hex = (len(groups)>1 and all(re.fullmatch(r"[0-9a-fA-F]{2}",g) for g in groups)
              or len(groups)==1 and bool(re.fullmatch(r"(?:[0-9a-fA-F]{2}){2,}",value))
              and (bool(re.search(r"[a-fA-F]",value)) or len(value)>=8))
    if is_hex:
        decoded = bytes.fromhex("".join(groups))
        if _readable_bytes(decoded):
            return "automatic hex",_decoded_text(decoded)
        # Do not treat ordinary IDs, hashes or invalid hex as a different encoding.
        return None
    # Base64 must have a recognizable shape; ordinary words, bare numbers,
    # UUIDs, URLs and sentences do not qualify. Require valid readable UTF-8.
    if not re.fullmatch(r"[A-Za-z0-9+/_=-]+(?:\r?\n[A-Za-z0-9+/_=-]+)*",value):
        return None
    joined = value.replace("\r","").replace("\n","")
    if len(joined)<4 or not re.search(r"[A-Za-z]",joined):
        return None
    distinctive = bool(re.search(r"[=+/_-]",joined) or
                       (re.search(r"[A-Z]",joined) and re.search(r"[a-z]",joined)
                        and (re.search(r"[0-9]",joined) or re.search(r"[a-z][A-Z]|[A-Z]{2}",joined))))
    if not distinctive:
        return None
    try:
        decoded = _base64_bytes(joined)
    except ValueError:
        return None
    if _readable_bytes(decoded):
        return "automatic base64",_decoded_text(decoded)
    return None
