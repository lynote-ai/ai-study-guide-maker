"""Verify what a clock or a stated cap actually establishes.

Only reject a positive assertion when an explicit unknown or an
underdetermined charging interval makes the proposed answer unsafe.
No default end time, admission policy or tariff can be supplied by this code.
"""
from __future__ import annotations

import re
import unicodedata


def _fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


_UNKNOWN = re.compile(
    r"\b(?:unclear|unknown|uncertain|unspecified|undetermined|not enough|insufficient|depends on|"
    r"cannot (?:tell|determine|establish|conclude|confirm)|not necessarily|may be|might be)\b"
    r"|不能确定|无法|未知|未说明|不足以|不一定"
)
_OPEN = re.compile(
    r"\b(?:opens (?:at|from)|open from|open(?:s)? (?:daily|every|all day)|already open|explicitly open|"
    r"open until|opening time is \d{1,2}|(?:entry|access) (?:is )?(?:permitted|allowed) (?:from|before|until)|"
    r"(?:assum\w*|suppose|given that|if)\b[^.!?]{0,60}\b(?:open|available|admitted|accessible))\b"
    r"|已(?:经)?开门|开门时间为|(?:假设|若).{0,12}(?:开放|可入内)"
)
_UNSTATED = re.compile(
    r"\b(?:no opening (?:hours?|times?)|opening (?:hours?|times?) (?:are |is )?"
    r"(?:missing|unknown|not (?:stated|listed|given|provided)))\b|未(?:说明|给出|列出)(?:开放|开门|开馆)时间"
)
_CLOCK = r"(?:[01]?\d|2[0-3]):[0-5]\d"
_BEGIN = re.compile(rf"\b(?:from|(?:start|begin)(?:s|ning|ing)? at) {_CLOCK}\b|(?:从|开始于)\s*{_CLOCK}")
_SPAN = re.compile(
    rf"\b(?:from )?({_CLOCK}) (?:to|until|through|[-–]) ({_CLOCK})\b|({_CLOCK})(?:到|至)({_CLOCK})"
)
_DURATION = re.compile(
    rf"\b(?:ends?|ending|returns?|finishes?) at {_CLOCK}\b|\b(?:until|through) clos(?:e|ing)\b"
    r"|\b(?:\d+(?:\.\d+)?|one|two|three|half)[ -](?:hour|minute)[ -](?:session|booking|visit|slot|class)\b"
    r"(?! (?:cap|limit|maximum))"
    r"|\b(?:for|uses?|stays? for|lasting|lasts?) (?:exactly |the full )?(?:\d+|an?|one|two|three|half)\b"
    r"|\b(?:uses? the (?:full|entire)|as long as|longest permissible|fixed (?:fee|charge|duration)|"
    r"(?:uses?|lasts?|stays? for|books?) (?:the )?maximum|longest (?:possible|allowed)|"
    r"maximum (?:possible )?(?:session|booking)(?! duration)|(?:most|maximum) (?:they |we )?(?:can |will )?pay|"
    r"upper bound|how many credits[^?.]{0,40} at most|at most[, ]+how many credits|"
    r"flat (?:fee|rate)|maximum (?:cost|charge|fee|price)|at most how much|how much at most|"
    r"full paid|assum\w*|suppose|exactly)\b|用满|持续|按上限|最[高低]|(?:结束|归还)时间为|实际使用"
)
_MONEY = re.compile(r"[$€¥]?\s*\d{1,8}(?:\.\d{1,4})?\s*(?:credits?|dollars?|euros?|元|积分)?[。.]?")
_COST = re.compile(r"\b(?:total (?:cost|charge|fee|price)|how (?:much|many credits)|what .* pay)\b|总费用|应付")
_LIMIT = re.compile(r"\b(?:at most|up to|maximum|no longer than|must end by|closes at)\b|最多|不得超过|最迟|闭馆")
_METER = re.compile(r"\b(?:each|per) (?:(?:additional|subsequent) )?(?:half[- ]?)?(?:hours?|minutes?)\b|每(?:半)?小时")
_PARTIAL_UNKNOWN = re.compile(r"no rounding (?:rule|policy)|rounding .* (?:unspecified|not stated)|未规定取整")


def _minutes(clock: str) -> int:
    h, m = clock.split(":")
    return int(h) * 60 + int(m)


def _permission_issue(stem: str, answer: str, source: str) -> str:
    """Closing constrains end times. It does not grant access or authorize a lock-up."""
    if not re.search(_CLOCK, stem) or not re.search(r"clos(?:e[sd]?|ing)|闭馆|关门", source):
        return ""
    if re.search(r"^(?:no\b|cannot\b|neither\b|不)|\b(?:not (?:allowed|permitted)|cannot enter)\b", answer):
        return ""
    if re.search(r"\b(?:before closing|closing (?:deadline|constraint)|not yet closed|past closing)\b"
                 r"|闭馆前|未过关门时间", stem) and not re.search(r"\b(?:enter|visit|lock)\b", stem):
        return ""
    affirmative = re.search(r"^yes\b|\b(?:allowed|permitted|available|accessible|can enter)\b|可(?:以)?入内", answer)
    if re.search(r"\block(?:ing)?\b|锁门", stem) and affirmative:
        if not re.search(r"\block\w*\b|锁门", source) and not re.search(
                r"(?:assum\w*|suppose|policy|rule says)\b[^.?!]*\block|假设.{0,20}锁门", stem):
            return "unknown_lock_policy"
    if not _UNSTATED.search(source) or _OPEN.search(source + " " + stem):
        return ""
    if affirmative and re.search(r"\b(?:enter\w*|visit[s]?|entry|open|available|accessible)\b|进入|入内", stem):
        return "unknown_opening"
    return ""


def boundary_issue(q: dict, points: list[dict]) -> str:
    answer = _fold(next(o["text"] for o in q["options"] if o["id"] == q["correct_id"]))
    if _UNKNOWN.search(answer):
        return ""
    stem = _fold(q["stem"])
    source = _fold("\n".join(p["quote"] for p in points))
    permission = _permission_issue(stem, answer, source)
    if permission:
        return permission
    if (_UNSTATED.search(source) and not _OPEN.search(source + " " + stem)
            and not re.search(r"\bopen at \d", source)
            and re.search(_CLOCK, stem) and re.search(r"enter|will be open|入内|进入", stem)
            and not re.search(r"unknown|uncertain|cannot be sure|not enough|未必|无法确定", stem)):
        if (re.search(r"\b(?:can be entered|will be open|is open|are open|can enter)\b|可以进入|可以入内", answer)
                or (re.search(r"\bwhich\b.{0,36}\b(?:enter|open)\b", stem)
                    and re.fullmatch(r"(?:only )?(?:the )?[a-z]{2,15} (?:room|hall|wing)[.]?", answer))):
            return "unknown_opening"
    if not (_MONEY.fullmatch(answer) and _COST.search(stem) and _METER.search(source)
            and _LIMIT.search(stem + " " + source)):
        return ""
    if re.search(r"flat fee|minimum charge|lasts exactly|all (?:sessions|bookings) last|fixed (?:charge|cost)",source):
        return ""
    span = _SPAN.search(stem)
    if span:
        start, end = (span[1],span[2]) if span[1] else (span[3],span[4])
        elapsed = _minutes(end) - _minutes(start)
        if (_PARTIAL_UNKNOWN.search(source) and elapsed > 30 and elapsed % 30
                and re.search(r"first half[- ]hour (?:is )?free", source)
                and re.search(r"each (?:subsequent|additional) half[- ]hour", source)
                and not re.search(r"assum\w*|only (?:full|complete)|round|suppose|partial|fraction|maximum fee", stem)):
            return "unpriced_partial_unit"
    elif (_BEGIN.search(stem) and not _DURATION.search(stem)
          and re.search(r"\bmaximum (?:(?:possible|booking|session|allowed) )?duration|up to |can last|"
                        r"at most|longest possible", _fold(q["explanation"]))
          and not re.search(r"^(?:0+|0+\.0+) ",answer)):
        return "limit_as_duration"
    return ""
