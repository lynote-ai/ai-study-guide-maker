"""Detect billing policies inferred from an explicitly missing rounding rule."""
from __future__ import annotations

import re


_MISSING = re.compile(
    r"\bno rounding (?:rule|policy|method)|rounding (?:rule |policy |method )?(?:is )?"
    r"(?:not (?:specified|given|stated)|unspecified|unknown)"
    r"|(?:未|没有)(?:给出|说明|提供|明确|规定)?(?:零头|不足|取整|舍入)"
    r"|(?:取整|舍入|零头)(?:规则|方式|处理)?(?:未说明|未规定|不明)"
)
_PART = re.compile(r"\b(?:partial|partway|fractional|non-integer|remainder|incomplete)\b|零头|不足|尾段|不满")
_WHOLE_ONLY = re.compile(
    r"\b(?:(?:pay|charge|bill) only|only (?:pay|charge|bill)|"
    r"(?:fees?|charges?|rates?) (?:appl(?:y|ies) only|only appl(?:y|ies)) to)(?: for)? (?:the )?"
    r"(?:full|complete|whole) (?:half[- ]?)?(?:hours?|intervals?|periods?|blocks?|units?)\b"
    r"|(?:只|仅)(?:按|计算|收取|计入|计)?(?:完整的?|整)(?:半小时|小时|时段|计费单位)"
)
_POLICY = re.compile(
    r"\b(?:round(?:ed|s|ing)? (?:it |them )?(?:up|down)|pro[- ]?rat(?:e[ds]?|ing|a)|proportionally"
    r"|(?:cost|fee|price|charge) is (?:calculated )?based on (?:the )?(?:exact|actual) (?:number|time|duration)"
    r"|(?:as|in) exact fractions?|(?:incur|pay|charge|bill|cost)s? (?:the |a )?full (?:\d+[- ]\w+ |unit )?(?:charge|fee|rate|price)"
    r"|(?:charged|billed|counted|treated) (?:as (?:a |one )?(?:full|whole|complete)|in full)"
    r"|(?:ignore|discard) the remainder|(?:count only|only count) (?:full|complete|whole))\b"
    r"|向[上下]取整|按(?:实际(?:时长|分钟)|比例|分钟|整段|满额|(?:半|一)小时(?:计|收))"
    r"|算作(?:一|整|半)|舍去|补齐|进位|凑整"
)
_QUALIFIED = re.compile(
    r"\b(?:assume|assuming|suppose|hypothetical|whether|might|could|may|cannot|can't|"
    r"do(?:es)? not|must not|should not|not necessarily|incorrect|wrong|no basis|no (?:partial|remainder))\b"
    r"|假设|假如|是否|不一定|未必|无法|不能|不可|不应|不代表|并非|错误|(?:没有|无)零头(?!规则)"
)
_REJECTED = re.compile(
    r".{0,45}?(?:(?:is|are) (?:wrong|unsupported|unknown|unspecified|not (?:stated|specified|justified))"
    r"|没有依据|不成立|是错|未规定|不明确)"
)


_PREMISE = re.compile(r"^\s*(?:assume |assuming |suppose |if |假设|假如|如果|若)([^,，;；?？]+)(?:[,，;；]|$)")


def _asserts_policy(text: str, *, source: bool = False) -> bool:
    for sentence in re.findall(r"[^。！？.!?\n]+[?？]?", text):
        # A hypothetical question can explicitly supply its own billing rule.
        if source and (premise := _PREMISE.match(sentence)):
            sentence = premise[1]
        if sentence.endswith(("?", "？")):
            continue
        claim = _WHOLE_ONLY.search(sentence)
        if not claim and (_PART.search(sentence) or _MISSING.search(sentence)):
            claim = _POLICY.search(sentence)
        if not claim:
            continue
        before, after = sentence[:claim.start()], sentence[claim.end():]
        # A condition on elapsed time does not supply a new billing policy.
        if _QUALIFIED.search(before) or re.search(r"(?:\bif\b|如果|若)[^,，;；]*$", before):
            continue
        if re.search(r"\b(?:option|choice) \w+ assumes\b", before) and _MISSING.search(after):
            continue
        if _REJECTED.match(after):
            continue
        return True
    return False


def inferred_rounding(text: str, source: str) -> bool:
    """Flag an asserted rounding choice, never an omitted source alone."""
    source = source.casefold()
    return bool(_MISSING.search(source) and not _asserts_policy(source, source=True) and _asserts_policy(text.casefold()))
