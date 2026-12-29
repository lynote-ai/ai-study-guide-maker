"""Locally verify implied quantities without turning them into general premises.

Only a complete, affirmative clause with a closed set of matching facts is
removed from the *numeric check*. The learner and semantic reviewer always
see the original wording, including every condition and unit.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date
from fractions import Fraction

_CONTEXT = re.compile(
    r"假设|假如|如果|若|相反|错误|并非|不是|不应|可能|误以为|[?]|"
    r"\b(?:suppose|if|assuming|incorrect|mistake|hypothetical|not|instead|unless)\b"
)
_END = r"(?=$|[,。;!]|[.](?:\s|$))"
_INT = r"(?:0|[1-9]\d{0,7})"


def _stock(text: str) -> str | None:
    # No offsets for unknown movements or reservations of shipped stock.
    match = re.fullmatch(
        rf"(?:the )?opening stock(?: count)? was ({_INT}) ([a-z]{{2,24}})\. "
        rf"(?:the team |we )?(?:dispatched|shipped) ({_INT}) \2 before noon\. "
        rf"of the remaining \2, ({_INT}) were reserved and unavailable for new orders\. "
        r"no other stock moved before noon(?:, and the report stops at noon)?\.", text,
    )
    if not match:
        return None
    opening, unit, sent, held = match.groups()
    left = int(opening) - int(sent)
    available = left - int(held)
    if available < 0:
        return None
    return (
        rf"\bsubtract (?:the )?{sent} {unit} (?:dispatched|shipped) before noon, leaving {left} {unit}"
        rf"(?:\. (?:then )?subtract (?:the )?{held} reserved {unit}"
        rf"(?: that are unavailable for new orders)?, leaving {available} {unit} available to sell)?"
    )


def _notice(text: str) -> str | None:
    # Derive the day immediately preceding a dated change. Require the old
    # rule to continue up to that boundary and the year to be unambiguous.
    notice = re.fullmatch(
        rf"[^。]{{0,40}}旧票价为(?:每人每次)?({_INT})(文钱|元)。 "
        rf"[^。]{{0,30}}在(\d{{4}})年(\d{{1,2}})月(\d{{1,2}})日贴出告示,将票价改为(?:每人每次)?{_INT}\2。 "
        r"告示规定新票价从同年\4月(\d{1,2})日当天开始执行,在此之前一律沿用旧价。"
        r"(?: 现存档案只有这份票价告示和旧价表,两者都没有说明调价缘由。)?", text,
    )
    if not notice:
        return None
    price, unit, year, month, start, stop = notice.groups()
    try:
        opened = date(int(year), int(month), int(start))
        changed = date(int(year), int(month), int(stop))
    except ValueError:
        return None
    if opened >= changed:
        return None
    prior = changed.day - 1
    old = rf"旧票价(?:为)?(?:每人每次)?\(?{price}{unit}\)?"
    span = (
        rf"(?<![年月\d])(?:{year}年)?{month}月{start}日(?:\(公告日\))?[至到](?:{month}月)?{prior}日"
        rf"期间,?(?:\|,)?(?:应当?)?(?:仍?适用(?:的票价仍是)?{old}|{old}仍然适用"
        rf"|票价仍为(?:每人每次)?{price}{unit})"
    )
    relative = (
        rf"公告日(?:\({month}月{start}日\))?[至到]执行日前1[日天]"
        rf"(?:\({month}月{prior}日\))?(?:期间)?,?适用(?:{old}|旧票价)"
    )
    last_day = (
        rf"(?<![年月\d])(?:{year}年)?{month}月{prior}日(?:及之前)?仍适用{old}"
    )
    return rf"(?:{span}|{relative}|{last_day})"


def _measurements(text: str) -> str | None:
    # A denominator inferred from the roster is local to this exact mean.
    # In particular a measured zero is present and a missing reading is not.
    match = re.fullmatch(
        r"[^。]{1,32}记录1次读数,单位为([一-鿿]{1,4})。 "
        r"([二三四五六七八九])个时点中,([^。]{1,260})。 "
        r"第([二三四五六七八九])个时点(?:因[^。]{1,20})?没有读数。 "
        r"(?:小时)?均值只按实际有读数的时点计算。", text,
    )
    if not match:
        return None
    unit, n, recorded, last = match.groups()
    ordinals = "一二三四五六七八九"
    values = []
    fields = recorded.split(",")
    if n != last or len(fields) != ordinals.index(last):
        return None
    for pos, field in enumerate(fields):
        m = re.fullmatch(rf"第{ordinals[pos]}个时点(?:读数)?为({_INT}|零){unit}", field)
        if not m:
            return None
        values.append(0 if m[1] == "零" else int(m[1]))
    mean = Fraction(sum(values), len(values))
    if mean.denominator != 1:
        return None
    terms = r" *\+ *".join(map(str, values))
    return rf"均值 *(?:为|=) *\({terms}\) *[/÷] *{len(values)} *= *{mean}{unit}"


def clause_proof(facts: list[str], *, dates_only: bool = False) -> Callable[[str], str] | None:
    if not facts:
        return None
    source = " ".join(facts)
    pattern = _notice(source)
    if not dates_only and not pattern:
        pattern = _stock(source) or _measurements(source)
    if not pattern:
        return None
    proven = re.compile(pattern + _END)

    def check(line: str) -> str:
        return line if _CONTEXT.search(line) else proven.sub("|", line)
    return check
