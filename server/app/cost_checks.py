"""Tripwires for two explicit scope errors. Never supply a replacement value."""

from __future__ import annotations

import re
import unicodedata

_SCOPE = ("A reservation applies to the whole group. Subtract it once from the "
          "combined capacity, not from each component. Check the unit of each term.")
_INCLUDED = ("The unit cost already includes this charge. Reconcile each cost "
             "component before subtracting the same charge separately.")
_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_NUMBERS = {word: str(i) for i, word in enumerate(_WORDS)}
_NUMBERS.update(dict(zip("一二三四五六七八九", "123456789")))
_NUMBERS.update({"十": "10", "两": "2"})
_LITERAL = re.compile(r"\b(?:" + "|".join(_WORDS) + r")\b|(?<![一二三四五六七八九十百])"
                      r"[一二三四五六七八九十两](?![一二三四五六七八九十百])")
_COUNTER = re.compile(r"(?<![\d.])\d{1,8}(?![\d.]|%|,\d{3})")
_EACH = re.compile(
    r"\b(?:each|every|per)\s+([a-z]{2,24})\b"
    r"|每([个台套座张本册组车辆箱块件架间批班排列段盘条包页袋]?"
    r"[\u4e00-\u9fff]{0,5}?)(?=均|共|可|都|有|容|能|提供|需|预留|保留|留出|包含|中|内|只|为|的|分配|扣|剩|净|实际|装|\d|[,。: ])"
)
_RESERVED = re.compile(r"\b(?:reserv(?:ed|es?)|set aside|sets aside)\b|预留|保留|留出")
_CAUTION = re.compile(
    r"\b(?:not|never|wrong|mistake|incorrect|incorrectly|if|unless|assume|suppose|"
    r"would|could|cannot|instead of|avoid|new scenario|additional|without|no)\b"
    r"|n['’]t\b|不应|不能|不再|错误|不对|切勿|不可|无须|无需|不要|并非|避免|不必|不需|请勿|不含|未含|假设|假如|如果|若|另有|额外|[?？]"
)
_FEES = re.compile(r"\b(?:overhead|rent|shipping|setup fee|packing fee|delivery fee|"
                   r"handling fee|service fee|fixed fee)\b|运费|租金|房租|管理费|包装费|手续费|固定费(?:用)?")
_PAID = re.compile(
    r"(?:\b(?:unit|per[- ]unit) costs?\b|(?:单位|单件|每件)成本)"
    r".{0,22}?(?:\bincludes?\b|\binclusive of\b|已含|已(?:经)?(?:包括|包含|计入))"
)
_DEDUCT = r"(?:\b(?:deduct|subtract|minus|less)(?:ing|ed)?\b|扣除|扣掉|减去|减掉|(?<![a-z])-(?![a-z]))"
_OBJECT = r"\s*(?:the |该|这笔)?"
_COST = r"(?:\b(?:(?:total |per[- ]unit |unit |combined )?costs?)\b|(?:单位|单件|总|每件)?成本)"


def _lines(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).casefold().replace("−", "-")
    return [s.strip() for s in re.split(r"[\n。!;]|(?<!\d)\.|\.(?!\d)", text) if s.strip()]


def _scopes(sentence: str) -> set[str]:
    return {a or b for a, b in _EACH.findall(sentence) if a or b}


def _one_number(sentence: str) -> str:
    values = _COUNTER.findall(_LITERAL.sub(lambda m: _NUMBERS[m[0]], sentence))
    return values[0] if len(values) == 1 and int(values[0]) > 0 else ""


def _mentions(noun: str, sentence: str) -> bool:
    if not noun.isascii():
        return noun in sentence
    forms = [noun, noun + "s", noun + "es"]
    if noun.endswith("f"):
        forms.append(noun[:-1] + "ves")
    return re.search(r"\b(?:" + "|".join(forms) + r")\b", sentence) is not None


def _double_reservation(facts: list[str], claims: list[str]) -> bool:
    # Require both levels to be explicitly linked in the source and a literal
    # calculation on the *component*. An unscoped subtraction proves nothing.
    reservations = [s for s in facts if _RESERVED.search(s)]
    if len(reservations) != 1 or _CAUTION.search(reservations[0]):
        return False
    parent = _scopes(reservations[0])
    reserved = _one_number(reservations[0])
    if not reserved or len(parent) != 1:
        return False
    group = parent.pop()
    for fact in facts:
        units = _scopes(fact)
        if len(units) != 1 or group in units or _CAUTION.search(fact):
            continue
        unit = units.pop()
        links = [s for s in facts if _mentions(group, s) and _mentions(unit, s)]
        if not any(not _CAUTION.search(s) for s in links) or any(re.search(
            r"(?:\b(?:one|1|single) |一|1)" + unit + r"(?=\b|[\u4e00-\u9fff])", s
        ) for s in links):
            continue
        # "in one group" names the parent, not a second capacity.
        size = _one_number(fact.replace("one " + group, "").replace("一" + group, ""))
        if not size or int(size) <= int(reserved):
            continue
        subtraction = re.compile(r"(?<![\d.])" + size + r"\s*-\s*" + reserved + r"(?![\d.])")
        for claim in claims:
            if _scopes(claim) != {unit}:
                continue
            match = subtraction.search(claim)
            if match and not re.search(r"[*/×÷+]\s*$", claim[:match.start()]):
                return True
    return False


def _double_charge(facts: list[str], claims: list[str]) -> bool:
    for fact in facts:
        paid = _PAID.search(fact)
        if not paid or _CAUTION.search(fact):
            continue
        fees = _FEES.findall(fact[paid.end():])
        if len(fees) != 1:
            continue
        fee = re.escape(fees[0])
        repeat = re.compile(_DEDUCT + _OBJECT + _COST + r".{0,30}?" + _DEDUCT + _OBJECT + fee)
        again = re.compile(r"(?:\b(?:deduct|subtract) (?:the )?" + fee + r" again\b|"
                           r"(?:再|重复|再次)(?:扣除|减去|扣掉)" + fee + ")")
        if any(repeat.search(s) or again.search(s) for s in claims):
            return True
    return False


def lesson_cost_issue(text: str, evidence: str) -> str:
    """Return a targeted revision reason only for a supported contradiction."""
    facts = _lines(evidence)
    claims = [s for s in _lines(text) if s not in facts and not _CAUTION.search(s)]
    if claims and _double_reservation(facts, claims):
        return _SCOPE
    if claims and _double_charge(facts, claims):
        return _INCLUDED
    return ""


def cost_issue(question: dict, evidence: str) -> str:
    """Check instruction and feedback, never distractors or hypothetical stems."""
    if _CAUTION.search(question.get("stem", "").casefold().rstrip(" ?？")):
        return ""
    text = "\n".join(question.get(k, "") for k in ("hint", "explanation"))
    return lesson_cost_issue(text, evidence)
