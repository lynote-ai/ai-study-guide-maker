"""Small, exact, same-day clock calculations for grounded lesson prose."""

from __future__ import annotations

import re
from decimal import Decimal

_CLOCK = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)(?:[ \t]*(am|pm)(?![a-z]))?")
_DURATION = re.compile(
    r"(?<![a-z0-9.])(\d{1,6}(?:\.\d{1,4})?)[ \t]*"
    r"(hours?\b|hrs?\b|minutes?\b|mins?\b|小时|分钟)"
)
_OP = re.compile(r"[ \t]*([-−+])[ \t]*")
_EQUAL = re.compile(r"[ \t]*=[ \t]*")
SMALL_NUMBERS = (
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty"
).split()
_WORD_DURATION = re.compile(
    rf"(?<![\w-])({'|'.join(SMALL_NUMBERS)})(?=[ \t]+(?:hours?|hrs?|minutes?|mins?)\b)"
)


def duration_words(text: str) -> str:
    """Canonical input is already case-folded."""
    text = re.sub(r"\bhalf(?:(?: an?)?[ \t]+|-)hour\b", "0.5 hours", text)
    text = re.sub(r"(?<![个\d])半小时", "0.5小时", text)
    return _WORD_DURATION.sub(lambda m: str(SMALL_NUMBERS.index(m[0])), text)


def _time(m: re.Match) -> tuple[int, int]:
    h = int(m[1])
    if m[3] and 1 <= h <= 12:
        h = h % 12 + (12 if m[3] == "pm" else 0)
    return h, int(m[2])


def clock_times(text: str) -> set[tuple[int, int]]:
    return {_time(m) for m in _CLOCK.finditer(text)}


def _minutes(m: re.Match) -> Decimal:
    factor = 60 if m[2].startswith("h") or m[2] == "小时" else 1
    return Decimal(m[1]) * factor


_BINARY = re.compile(
    r"(?<![\d.+/*−=-])(\d{1,6}(?:\.\d{1,4})?) *(hours?|minutes?|小时|分钟) *"
    r"([+−-]) *(\d{1,6}(?:\.\d{1,4})?) *\2 *= *(\d{1,6}(?:\.\d{1,4})?) *\2"
    r"(?=[.。](?!\d)|$)"
)
# duration_words converts “half-hour” into “0.5 hours” before validation.
_BLOCKS = re.compile(
    r"\. (?:that|this) (?:is|equals) (?:exactly )?(\d{1,6}) (\d{1,6}(?:\.\d{1,4})?) "
    r"(hours?|minutes?) (?:periods?|blocks?|intervals?)(?=[.](?!\d)|$)"
)


def _duration_equations(text: str, durations: set[Decimal]) -> str:
    """Keep dimensions while checking a closed duration calculation.

    Normalize only after checking both unit-bearing operands, the exact
    difference and any immediate conversion to equal periods. The plain
    equation parser still has to prove every literal from its own inputs.
    """
    pieces = []
    cursor = 0
    for m in _BINARY.finditer(text):
        if m.start() < cursor or text[:m.start()].rstrip().endswith(tuple("+*/−-")):
            continue
        a, b, total = map(Decimal, (m[1], m[4], m[5]))
        factor = 60 if m[2].startswith(("h", "小")) else 1
        if a*factor not in durations or b*factor not in durations:
            continue
        pieces.extend([text[cursor:m.start()], f"|{a} {m[3]} {b} = {total}|"])
        cursor = m.end()
        blocks = _BLOCKS.match(text, cursor)
        if blocks and blocks[3] == m[2]:
            period = Decimal(blocks[2])
            if period > 0 and period*factor in durations:
                pieces.append(f"|{total} / {period} = {blocks[1]}|")
                cursor = blocks.end()
    return "".join(pieces) + text[cursor:]


def _duration_prose(text: str, durations: set[Decimal]) -> str:
    """Allow e.g. 120 minutes for two hours, only when the unit is present.

    Never erase an operand from an arithmetic expression. Leave it to the
    normal exact-arithmetic checks instead of assuming interchangeable units.
    """
    text = _duration_equations(text, durations)

    def convert(m: re.Match) -> str:
        if _minutes(m) not in durations:
            return m[0]
        before = text[max(0, m.start() - 32):m.start()].rsplit("\n", 1)[-1].strip()
        after = text[m.end():m.end() + 32].split("\n", 1)[0].lstrip()
        if before in ("-", "*"):
            before = ""
        if re.search(r"[-+×÷−*/=]$", before) or re.match(r"[-+×÷−*/=]", after):
            return m[0]
        return "|"

    return _DURATION.sub(convert, text)


def time_facts(source: str) -> tuple[set[tuple[int, int]], set[Decimal]]:
    return clock_times(source), {_minutes(m) for m in _DURATION.finditer(strip_clocks(source))}


def check_times(
    text: str,
    source: str,
    *,
    facts: tuple[set[tuple[int, int]], set[Decimal]] | None = None,
) -> tuple[bool, list[tuple[str, Decimal | None]]]:
    """Split numerical prose at verified durations. Never expose clock digits as quantities.

    An explicit start +/- duration = end may introduce a clock reading. Both
    inputs must be known, and only later prose may reuse the result. Durations
    are checked in minutes. A same-day difference between known readings
    unlocks only the amount and unit actually written, after its equation.
    """
    # The caller can pass a scratch copy of a previously verified line's facts.
    known, durations = time_facts(source) if facts is None else facts
    cursor = 0
    parts = []
    segments = []
    valid = all(not m[3] or 1 <= int(m[1]) <= 12 for m in _CLOCK.finditer(text))
    while start := _CLOCK.search(text, cursor):
        parts.extend([text[cursor:start.start()], "|"])
        cursor = start.end()
        if _time(start) not in known:
            valid = False
        op = _OP.match(text, cursor)
        other = op and _CLOCK.match(text, op.end())
        equals = other and _EQUAL.match(text, other.end())
        if equals:
            elapsed = _DURATION.match(text, equals.end())
            h, m = _time(start)
            eh, em = _time(other)
            if (
                op[1] == "+" or _time(other) not in known or not elapsed
                or (h - eh) * 60 + m - em != _minutes(elapsed)
                or _EQUAL.match(text, elapsed.end())
            ):
                valid = False
                continue
            segments.append((_duration_prose("".join(parts), durations), Decimal(elapsed[1])))
            durations.add(_minutes(elapsed))
            parts = ["|"]
            cursor = elapsed.end()
            continue
        span = op and _DURATION.match(text, op.end())
        equals = span and _EQUAL.match(text, span.end())
        end = equals and _CLOCK.match(text, equals.end())
        if equals and not end:
            valid = False
        if not end:
            continue
        h, m = _time(start)
        eh, em = _time(end)
        minutes = _minutes(span)
        delta = minutes if op[1] == "+" else -minutes
        if (
            minutes not in durations or 60 * h + m + delta != 60 * eh + em
            or _EQUAL.match(text, end.end())
        ):
            valid = False
        else:
            known.add(_time(end))
        cursor = end.end()
    parts.append(text[cursor:])
    segments.append((_duration_prose("".join(parts), durations), None))
    return valid, segments


def strip_clocks(text: str) -> str:
    return _CLOCK.sub(" ", text)
