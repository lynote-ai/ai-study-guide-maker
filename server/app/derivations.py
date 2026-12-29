"""Narrow arithmetic checks. No code evaluation or guesses about missing calculations."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from operator import add, mul, sub, truediv

_SYMBOLS = str.maketrans("−×÷", "-*/")
_OPS = {"+": add, "-": sub, "*": mul, "/": truediv}
_TOKEN = re.compile(r"(?:[0-9]*\.)?[0-9]+%?|[()+*/-]")
# A full stop that ends a sentence must not join two separate equations.
_RUN = re.compile(r"(?:[0-9()=≈%+*/ \t-]|\.(?=[0-9]))+")
_NUMBER = re.compile(r"(?:[0-9]*\.)?[0-9]+%?")


class _UnprovedOperand(ValueError):
    """A literal in an otherwise parseable expression lacks a premise."""


@dataclass(frozen=True)
class _Expr:
    value: Fraction
    op: str = ""
    left: _Expr | None = None
    right: _Expr | None = None

    def reduces_to(self, other: _Expr) -> bool:
        """Each displayed subtotal must replace the exact branch it came from."""
        if self.value != other.value:
            return False
        if not other.op:
            return True
        return (self.op == other.op and self.left.reduces_to(other.left)
                and self.right.reduces_to(other.right))


def _parse(expr: str, known: set[Fraction | Decimal] | None = None) -> _Expr:
    """Parse decimal arithmetic using exact fractions. Payload size bounds recursion."""
    if len(expr) > 160:
        raise ValueError
    tokens = _TOKEN.findall(expr)
    if len(tokens) > 48 or "".join(tokens) != re.sub(r"\s", "", expr):
        raise ValueError
    index = 0

    def expression(minimum: int = 0) -> _Expr:
        nonlocal index
        if index >= len(tokens):
            raise ValueError
        token = tokens[index]
        index += 1
        if token == "(":
            node = expression()
            if index >= len(tokens) or tokens[index] != ")":
                raise ValueError
            index += 1
        else:
            negative = token == "-"
            if negative and index < len(tokens):
                token = tokens[index]
                index += 1
            if not _NUMBER.fullmatch(token) or len(token) > 24:
                raise ValueError
            value = Fraction(token.rstrip("%"))
            if token.endswith("%"):
                value /= 100
            if negative:
                value = -value
            if known is not None and value not in known:
                raise _UnprovedOperand
            node = _Expr(value)
        while index < len(tokens) and tokens[index] in _OPS:
            op = tokens[index]
            precedence = 2 if op in "*/" else 1
            if precedence < minimum:
                break
            index += 1
            rhs = expression(precedence + 1)
            node = _Expr(_OPS[op](node.value, rhs.value), op, node, rhs)
        return node

    result = expression()
    if index != len(tokens):
        raise ValueError
    return result


def _evaluate(expr: str, known: set[Fraction | Decimal] | None = None) -> Fraction:
    return _parse(expr, known).value


# Keep spoken equations in reading order. An equality sign inserted here
# still goes through the very same exact arithmetic and provenance checks.
_SPOKEN = re.compile(
    r"(?<![\da-zA-Z.+*/%^-])(\d{1,15}(?:\.\d{1,8})?%?) *"
    r"(加上?|减去?|乘以?|除以) *(\d{1,15}(?:\.\d{1,8})?%?) *,? *(?:等于|结果是) *(?=-?\d)"
)


def _operator(m: re.Match) -> str:
    symbol = {"加": "+", "减": "-", "乘": "*", "除": "/"}[m[2][0]]
    return f"{m[1]} {symbol} {m[3]} = "


_START = r"(?<![a-zA-Z0-9_.+*/=%^-])"
_END = r"(?=$|[,。;!]|[.](?:\s|$))"
_SCALAR = r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,6})?"
# Only a displayed solution to a *single* multiplication equation may
# introduce a value. Never search for coefficients among source numbers.
_LINEAR = re.compile(
    rf"{_START}({_SCALAR}) *\*? *([a-z]) *= *({_SCALAR}) *"
    r"(?:[,;。.] *(?:解得|可得|得到|所以|因此|so\b|hence\b|thus\b|therefore\b)? *[,]? *|=> *|→ *)"
    rf"\2 *= *({_SCALAR}) *{_END}", re.I,
)
_EN_OPS = {"plus": "+", "minus": "-", "times": "*", "multiplied by": "*", "divided by": "/"}
_EN_CALC = re.compile(
    rf"{_START}({_SCALAR}%?) +(plus|minus|times|multiplied by|divided by) +({_SCALAR}%?)"
    rf"(?: *, *which +| +)(?:equals|is) +({_SCALAR}(?: */ *{_SCALAR})?%?)"
    rf"(?: +or +({_SCALAR}%))?{_END}", re.I,
)
_COMPLEMENT = re.compile(
    rf"{_START}([0-9]{{1,12}}) +non-?(attendees|participants|members) *"
    r"\( *([0-9]{1,12}) +total(?: +(?:respondents|participants|people))? +minus +"
    r"([0-9]{1,12}) +\2 *\)(?![ *]*[=+*/^-])", re.I,
)
_UNSAFE_CONTEXT = re.compile(
    r"假设|假如|如果|若|错误|不是|并非|举例|[?？]|\b(?:if|assum\w*|suppose|not|wrong|incorrect|unless)\b",
    re.I,
)


def _explicit_calculations(text: str) -> str | None:
    """Translate local identities for the ordered provenance pass, never evaluate prose."""
    if (re.search(r"收支(?:相抵|平衡)|盈亏平衡", text)
            and re.search(r"净(?:贡献|收益|收入|利润)(?:\([^()。]{1,28}\))? *(?:除以|/) *固定(?:费用|成本|支出)", text)
            and not re.search(r"不要|不可|不应|不能|避免|错误|并非", text)):
        return None
    unsafe = _UNSAFE_CONTEXT.search(text)
    for pattern in (_LINEAR, _EN_CALC, _COMPLEMENT):
        parts = []
        pos = 0
        for match in pattern.finditer(text):
            prefix = text[pos:match.start()]
            if re.search(r"[+*/=^-] *$", prefix) or unsafe:
                return None
            parts.append(prefix)
            if pattern is _LINEAR:
                # ax=b, x=c -> b/a=c. The parser below checks a, b and c
                # exactly, including zero divisors and previously proven steps.
                parts.append(f"|{match[3]}/{match[1]}={match[4]}|")
            elif pattern is _COMPLEMENT:
                parts.append(f"|{match[3]}-{match[4]}={match[1]}|")
            else:
                alternative = "=" + match[5] if match[5] else ""
                parts.append(f"|{match[1]}{_EN_OPS[match[2].lower()]}{match[3]}={match[4]}{alternative}|")
            pos = match.end()
        if parts:
            text = "".join(parts) + text[pos:]
    # Do not let a malformed solution fall through to the bare-number pass
    # just because its claimed result already appears in the source.
    if re.search(r"\d *\*? *[a-z] *= *\d[^。;\n]{0,32}?[a-z] *= *\d", text, re.I):
        return None
    return text


def verified_numbers(
    text: str,
    supported: set[Decimal],
    numbers: Callable[[str], set[Decimal]],
    *,
    previous: set[Fraction | Decimal] | None = None,
    reasons: list[str] | None = None,
) -> bool:
    """Check new literals in reading order. Only a written, exact result unlocks reuse.

    A verified clock difference splits the prose into segments. Carry forward
    values from successful segments only, never values from a later equation.
    """
    def reject(reason: str) -> bool:
        if reasons is not None:
            reasons.append(reason)
        return False

    text = _SPOKEN.sub(_operator, text.translate(_SYMBOLS))
    text = re.sub(r"(?m)^[ \t]*[-*] +", "", text)
    text = re.sub(r"(?<!\w)\*\*([^\n]{1,160}?)\*\*(?!\w)", r"\1", text)
    text = _explicit_calculations(text)
    if text is None:
        return reject("invalid_equation")
    # Labels after quantities are not operands. Keep numeric parentheses intact.
    text = re.sub(r"(?<=\d)[ \t]+\([a-zA-Z \u4e00-\u9fff]{1,36}\)(?=[ \t]*[-–+*/=])", "", text)
    text = re.sub(r"(?<=\d) *– *(?=\d)", " - ", text)
    # Separate a textual gloss after a result, e.g. "= 75% (conditional share)".
    # Numeric parentheses or an unfinished expression must still be evaluated.
    text = re.sub(
        r"(?<=[\d%])[ \t]*(?=\([a-zA-Z\u4e00-\u9fff][a-zA-Z \u4e00-\u9fff]{0,60}\)"
        r"(?![ \t]*[+*/=-]))", "|", text,
    )
    known: set[Fraction | Decimal] = set(supported)
    if previous is not None:
        known.update(previous)
    offset = 0
    for match in _RUN.finditer(text):
        raw = match.group().strip()
        if raw.startswith("==") and "=" not in raw[2:]:
            # Code comparison with a named variable, e.g. "count == 7".
            # Its literal must still be grounded in the ordinary prose pass.
            continue
        if raw.startswith("="):
            raw = raw[1:].strip()  # A label such as "Net = 10 - 4 = 6".
        if ("=" not in raw and "≈" not in raw) or not any(c.isdigit() for c in raw):
            continue
        if numbers(text[offset : match.start()]) - known:
            return reject("unproved_value")
        if len(raw) > 160:
            return reject("invalid_equation")
        # Refuse to accept a fragment of unsupported syntax, e.g. "1e3+2=5".
        if (
            match.start()
            and re.match(r"[a-zA-Z0-9_^]", text[match.start() - 1])
            and match.group()[0] not in " \t="
        ):
            return reject("invalid_equation")
        if re.match(r"(?:[eE][+-]?\d|[\^_])", text[match.end() : match.end() + 3]):
            return reject("invalid_equation")
        # A displayed approximation must be explicit, a terminal ratio
        # converted to a percentage, rounded to its shown precision. Never
        # add the rounded value or either operand to the premise pool.
        if "≈" in raw:
            m = re.fullmatch(r"(\d{1,15}) *\/ *([1-9]\d{0,14}) *≈ *(\d{1,15})\.(\d{1,6})%", raw)
            if not m:
                return reject("invalid_equation")
            top, bottom = int(m[1]), int(m[2])
            if top not in known or bottom not in known:
                return reject("unproved_operand")
            scaled = Fraction(top * 100 * 10**len(m[4]), bottom)
            nearest = int(m[3] + m[4])
            # No convention for half ties was supplied.
            if abs(scaled - nearest) >= Fraction(1, 2):
                return reject("wrong_result")
            offset = match.end()
            continue
        left, *rest = (part.strip() for part in raw.split("="))
        # In a ratio converted to percent, a terminal ×100% is an identity.
        # Neither 1 nor 100 becomes a free-standing supported input.
        if "/" in left and rest[-1].endswith("%"):
            left = re.sub(r"\*[ \t]*100%$", "", left).rstrip()
        try:
            root = _parse(left, known)
            result = root.value
            for index, step in enumerate(rest):
                # A sign on a displayed scalar is not a new operator.
                # Keep the left operand parser strict, including e.g. 1++2.
                if step.startswith("+") and _NUMBER.fullmatch(step[1:]):
                    step = step[1:]
                # An exact fraction can name a result. Its numerator and
                # denominator do not become evidence for later claims.
                if not (_NUMBER.fullmatch(step.removeprefix("-"))
                        or re.fullmatch(r"-?[0-9]{1,20}[ \t]*/[ \t]*[1-9][0-9]{0,19}", step)):
                    # An intermediate expression may simplify branches, but
                    # cannot introduce arbitrary operands with the same sum.
                    partial = _parse(step)
                    if index == len(rest) - 1 or not root.reduces_to(partial) or root == partial:
                        return reject("invalid_equation")
                    root = partial
                else:
                    if _evaluate(step) != result:
                        return reject("wrong_result")
                    # After a final literal/fraction, only equivalent result
                    # forms may follow. Do not unlock any intermediate values.
                    root = _Expr(result)
        except _UnprovedOperand:
            return reject("unproved_operand")
        except (ValueError, ZeroDivisionError):
            return reject("invalid_equation")
        known.add(result)
        offset = match.end()
    if numbers(text[offset:]) - known:
        return reject("unproved_value")
    if previous is not None:
        previous.update(known)
    return True


_GENERAL = re.compile(
    r"(?:which(?: of (?:these|the following))? (?:calculations?|equations?|equality)"
    r"(?: below)? is (?:correct|true|valid)|(?:以下|下列|下面)?哪(?:一)?[项个种道](?:的)?"
    r"(?:算式|等式|计算|运算)(?:结果)?(?:是)?(?:正确|成立)(?:的)?)"
)


def verified_choices(question: dict) -> bool:
    """Reject ambiguous arithmetic-only keys. A scoped word problem needs semantic review."""
    stem = question.get("stem")
    options = question.get("options")
    if not isinstance(stem, str) or len(stem) > 500:
        return True
    if not isinstance(options, list) or not 2 <= len(options) <= 4:
        return True
    text = unicodedata.normalize("NFKC", stem).strip().casefold().rstrip("?。.!")
    ask = re.split(r"[.!?。]", text)[-1].strip()
    if not _GENERAL.fullmatch(ask):
        return True
    matches = 0
    for option in options:
        line = option.get("text") if isinstance(option, dict) else None
        if not isinstance(line, str) or len(line) > 300:
            continue
        line = unicodedata.normalize("NFKC", line).translate(_SYMBOLS).strip().rstrip(".。")
        # A named calculation can still be checked numerically, e.g. "Share = 2/4 = 50%".
        if re.search(r"(?:不|非|错|假|\b(?:not|wrong|false|incorrect)\b)", line, re.I):
            continue
        line = re.sub(r"^[^=0-9]+=", "", line, count=1)
        if "=" not in line:
            continue
        try:
            values = [_evaluate(side) for side in line.split("=")]
        except (ValueError, ZeroDivisionError):
            continue
        if len(set(values)) == 1:
            matches += 1
    return matches < 2
