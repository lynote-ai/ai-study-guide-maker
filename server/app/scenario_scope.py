"""Make an implicit population explicit in a NEW hypothetical exercise.

This does not assert anything about an actual inspection. The changed exercise
must still be re-reviewed and solved independently, before any answer is shown.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP

_NEW = re.compile(r"^(?:假设|某|另一|另有一|新一|一批)")
_TOTAL = re.compile(r"(?:到货|收到|交付)([1-9]\d{0,7})件")
_FAILED = re.compile(r"初(?:报|检)(?:发现|有|标出)?(?:其中)?(?:不合格|未通过)([1-9]\d{0,7})件")
_FAILED_AFTER = re.compile(r"初(?:报|检)(?:发现|有|标出)?([1-9]\d{0,7})件(?:不合格|未通过)")
_FIXED = re.compile(
    r"(?:复核|复查)(?:后)?(?:确认|发现)?(?:其中)?([1-9]\d{0,7})件"
    r"(?:误判\((?:均)?由不合格改为合格\)|(?:由不合格)?改为合格)"
)
_GUARDED = re.compile(
    r"未检|抽检|抽查|抽样|不详|样本|部分|缺少|无法|未说明|知道|推断|未给|未定|未知|足够|至少|至多|是否"
    r"|没有检|未全部|未完成|全部|全数|每件|全检|均已|没有全部|如果|除非|仅检|只检|分批|明确|不确定|反例|假如"
)
_PERCENT = re.compile(r"(?:0|[1-9]\d?|100)(?:\.\d{1,3})?%")


def explicit_population(q: dict) -> dict:
    if q["kind"] != "application":
        return q
    text = unicodedata.normalize("NFKC", q["stem"]).replace(" ", "")
    if (not _NEW.match(text) or _GUARDED.search(text) or
            not re.search(r"(?<!不)合格率(?:是|为)?多少\?$", text)):
        return q
    # A single scenario with exactly three unambiguous counts in order.
    # Never infer a missing numerical input or override an exception.
    fields = [rx.findall(text) for rx in (_TOTAL, _FAILED, _FIXED)]
    fields[1].extend(_FAILED_AFTER.findall(text))
    if any(len(v) != 1 for v in fields) or re.findall(r"\d+", text) != [v[0] for v in fields]:
        return q
    if not any(re.search(r"全部(?:完成)?检验", p["quote"]) for p in q["evidence"]):
        return q
    n, bad, fixed = [int(v[0]) for v in fields]
    if not fixed <= bad <= n:
        return q
    exact = Decimal(100 * (n - bad + fixed)) / n
    candidates = []
    for option in q["options"]:
        text = unicodedata.normalize("NFKC", option["text"]).strip()
        if not _PERCENT.fullmatch(text):
            return q
        value = Decimal(text[:-1])
        if value > 100:
            return q
        if value == exact.quantize(value, rounding=ROUND_HALF_UP):
            candidates.append((option["id"], value))
    if len(candidates) != 1 or candidates[0][0] != q["correct_id"]:
        return q
    value = candidates[0][1]
    prefix = "本题假设这批到货的每一件都已完成检验。"
    if value != exact:
        decimals = -value.as_tuple().exponent
        prefix += f"百分数按四舍五入保留{decimals}位小数。" if decimals else "百分数四舍五入到整数。"
    stem = prefix + q["stem"]
    return {**q, "stem": stem} if len(stem) <= 500 else q
