"""Small, private, bounded diagnostics and deterministic answer checks."""
import ast
import re
import time
from collections import Counter, OrderedDict
from adaptive import available_mib

class RuntimeMonitor:
    def __init__(self):
        self.headroom = None
        self.minimum = None
        self.residency = "not_checked"
        self.backup = "not_checked"
        self.routes = Counter()
        self.latency_sum = 0.0
        self.completed = 0
        self.last = OrderedDict()

    def sample(self):
        self.headroom = available_mib()
        if self.headroom is not None:
            self.minimum = self.headroom if self.minimum is None else min(self.minimum, self.headroom)
        return self.headroom

    def record(self, key, route, model, elapsed):
        self.routes[route] += 1
        self.completed += 1
        self.latency_sum += max(0, elapsed)
        self.last[key] = (route, model, max(0, elapsed))
        self.last.move_to_end(key)
        while len(self.last) > 128:
            self.last.popitem(last=False)

    def clear(self, key):
        self.last.pop(key, None)

    def last_answer(self, key):
        row = self.last.get(key)
        if not row:
            return "No recent answer route is recorded for you in this channel."
        route, model, elapsed = row
        return f"Previous answer: {route} | {model} | {elapsed:.1f}s."

    def snapshot(self):
        return {"memory_headroom_mib": self.headroom, "minimum_headroom_mib": self.minimum,
                "model_residency": self.residency, "backup_integrity": self.backup,
                "answer_routes": dict(self.routes),
                "average_answer_latency_seconds": round(self.latency_sum / max(1, self.completed), 2)}


def route_question(text):
    return bool(re.fullmatch(r"(?:(?:hey|hi|oi)\s+)?(?:dave[,!: ]+)?(?:which model answered(?: that| me)?|what model answered(?: that| me)?|which ai answered(?: that)?|was that (?:the )?cloud(?: model)?)[.!?]*", text.strip(), re.I))


def code_check(answer):
    """Syntax only, never execute generated or provided code."""
    blocks = re.findall(r"```(?:python|py)\s*\n([\s\S]*?)```", answer, re.I)
    bad = 0
    for block in blocks[:4]:
        if len(block) > 6000:
            continue
        try:
            ast.parse(block)
        except (SyntaxError, ValueError, RecursionError):
            bad += 1
    return bad


def arithmetic_discrepancies(answer):
    """Compare a few standalone arithmetic assertions exactly or to stated precision.
    No judgement of formulas, examples expressly marked wrong, or code."""
    from calculator import calculate, CalculationError, format_result
    from fractions import Fraction
    text = re.sub(r"```[\s\S]*?```|`[^\n`]*`", "", answer)
    corrections = []
    for line in text.splitlines()[:80]:
        if re.search(r"\b(?:wrong|incorrect|false|not|example of an error)\b", line, re.I):
            continue
        clean = line.strip().strip("*").strip()
        m = re.fullmatch(r"([0-9.()+*/×÷−\- ]{3,100})\s*=\s*(-?\d{1,15}(?:\.\d{1,10})?)\s*[.!]?", clean)
        if not m or not re.search(r"[+*/×÷−-]", m[1]):
            continue
        try:
            actual, claimed = calculate(m[1]), Fraction(m[2])
            digits = len(m[2].partition(".")[2])
            tolerance = Fraction(1, 2 * (10 ** digits)) if digits else Fraction(0)
            if abs(actual-claimed) > tolerance:
                corrections.append(f"{m[1].strip()} = {format_result(actual)}, not {m[2]}")
        except (CalculationError, ValueError):
            continue
        if len(corrections) == 3:
            break
    return corrections



def project_request(text):
    from adaptive import safe_memory
    value = re.sub(r"^(?:dave[,!: ]+)\s*", "", text.strip(), flags=re.I)
    m = re.fullmatch(r"(?:save|remember) project[: ]+([^:\n]{1,55}):\s*(.{1,100})", value, re.I)
    if m and safe_memory(m[1]) and safe_memory(m[2]):
        return "save", m[1].strip(), m[2].strip()
    m = re.fullmatch(r"(?:finish|complete|remove) project[: ]+(.{1,55})", value, re.I)
    if m and safe_memory(m[1]):
        return "finish", m[1].strip(), ""
    return None
