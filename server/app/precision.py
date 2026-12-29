"""Require an explicit precision for a rounded numerical mean.

Never change an answer. A prompt clarification is proposed before semantic
review and the independent solver, only for a checkable quotient. Exact rational arithmetic
must establish any conversion from a displayed equality to an approximation.
"""
from __future__ import annotations

import re
import unicodedata
from fractions import Fraction

_MEAN = re.compile(r"平均(?:分|数|值|成绩)|\b(?:mean|average)(?: (?:score|mark))?\b", re.I)
_PRECISION = re.compile(
    r"精确到|保留|取整|四舍五入|约(?:为|等于)|精确值|几位小数|不舍入|分数形式"
    r"|\b(?:exact|exactly|round(?:ed|ing)?|nearest|approximate(?:ly)?|decimal places?)\b", re.I,
)
_VALUE = re.compile(r"(\d{1,10})(?:\.(\d{1,4}))?\s*(分|points?|marks?)?", re.I)
_QUOTIENT = re.compile(r"(?<![\d.])(\d{1,12})\s*[/÷]\s*([1-9]\d{0,8})(?![\d.]\d)")
_APPROX = re.compile(r"≈|约为|四舍五入|舍入|\b(?:round(?:ed|s|ing)?|approximately|about)\b", re.I)


def clarify_mean_precision(q: dict) -> dict | None:
    stem = q["stem"]
    if not _MEAN.search(stem):
        return q
    proof = unicodedata.normalize("NFKC", q["explanation"])
    parts = [_VALUE.fullmatch(o["text"].strip()) for o in q["options"]]
    if not all(parts) or len({(m[3] or "").lower().rstrip("s") for m in parts}) != 1:
        return q
    answer = next(m for m, o in zip(parts, q["options"], strict=True) if o["id"] == q["correct_id"])
    places = len(answer[2] or "")
    scale = 10 ** places
    units = int(answer[1] + (answer[2] or ""))
    # Only intervene when a final, literal quotient can be verified. A ratio
    # inside a longer expression may have a different role from the mean.
    candidates = list(_QUOTIENT.finditer(proof))
    if not candidates:
        return q
    # An exact fraction in parentheses can follow the evaluated quotient.
    calculations = [v for v in candidates if re.match(r"\s*(?:=|≈|约为)", proof[v.end():])]
    last = (calculations or candidates)[-1]
    if re.search(r"[+\-×*/÷(]\s*$", proof[:last.start()]) or re.match(
        r"\s*[+\-×*/÷)]", proof[last.end():]
    ):
        return q
    raw = Fraction(int(last[1]), int(last[2])) * scale
    distance = abs(raw - units)
    if distance == 0 or distance > Fraction(1, 2):
        return q
    tail = proof[last.end():]
    equality = re.match(r"\s*=\s*(\d{1,12}(?:\.\d{1,8})?)(?!\d|\.\d)", tail)
    corrected = None
    if equality and not tail[equality.end():].startswith(("...", "…", "/", "÷")):
        if Fraction(equality[1]) * scale != raw:
            # Only the approximation symbol can change. Require the same
            # stated unit and the exact option value, with no rounding ties.
            suffix = tail[equality.end():].lstrip()
            pos0 = last.end() + equality.end()
            if (not answer[3] or not suffix.startswith(answer[3]) or
                    Fraction(equality[1]) * scale != units or distance >= Fraction(1, 2)
                    or _PRECISION.search(stem) or proof[last.start():pos0] != q["explanation"][last.start():pos0]
                    or len(unicodedata.normalize("NFKC",q["explanation"][:last.start()])) != last.start()):
                return None
            pos = last.end() + equality[0].index("=")
            corrected = q["explanation"][:pos] + "≈" + q["explanation"][pos+1:]
    if _PRECISION.search(stem):
        return q
    if (distance == Fraction(1, 2) or (not corrected and not _APPROX.search(tail)) or
            any(_PRECISION.search(r["quote"]) for r in q.get("evidence", []))):
        return None
    # Do not create a tie by rounding another available answer to the key.
    for m, option in zip(parts, q["options"], strict=True):
        other = Fraction(m[1] + "." + (m[2] or "0")) * scale
        if option["id"] != q["correct_id"] and abs(other - units) <= Fraction(1, 2):
            return None
    if re.search(r"[\u4e00-\u9fff]", stem):
        cue = f"最终结果四舍五入到小数点后{places}位。" if places else "最终结果四舍五入到整数。"
    elif re.search(r"\b(?:mean|average)\b", stem, re.I):
        cue = ("Round the final mean to the nearest integer." if not places else
               f"Round the final mean to {places} decimal place{'s' if places > 1 else ''}.")
    else:
        return None
    return {**q, "stem": stem.rstrip() + " " + cue, "explanation": corrected or q["explanation"]}
