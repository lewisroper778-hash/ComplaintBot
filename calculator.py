"""Small, deterministic arithmetic engine. No eval, imports or user code."""
import ast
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


def chat_calculation(text):
    """Return a verified reply for supported standalone requests, else None."""
    text = re.sub(r"^dave[,!: ]+\s*", "", text.strip(), flags=re.I)
    result = passenger_calculation(text)
    if result is not None:
        return result
    candidate = re.sub(r"^(?:calculate|what is|what's|work out)\s+", "", text, flags=re.I)
    candidate = candidate.rstrip("?=").strip()
    normalized = candidate.replace("×", "*").replace("÷", "/").replace("−", "-")
    if not _EXPRESSION.fullmatch(normalized) or not re.search(r"[+*/%×÷-]", candidate):
        return None
    try:
        return f"`{candidate}` = **{format_result(calculate(candidate))}**"
    except CalculationError as exc:
        return str(exc)
