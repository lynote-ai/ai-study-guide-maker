"""Render evidence from verified IDs and validate answers without showing the key."""

from __future__ import annotations

import re

from .db import dump_json
from .llm import ConfigurationError, LLMError, chat_json
from .prompts import SOLVE_SYSTEM
from .state_checks import state_issue
from .reasoning_scope import lesson_issue, question_issue
from .feedback import inconsistent_conclusion

INTERRUPTED = "Independent answer check was interrupted."
INCOMPLETE = "Incomplete independent answer check."


# Consequences are substantive claims. There must be evidence even when the
# consequence sounds like an ordinary real-world convention.
_SANCTION = re.compile(
    r"\b(?:penalt(?:y|ies)|penali[sz](?:e|ed|ation)|fines?|fined|late[- ]fees?|"
    r"late[- ]charges?|surcharges?)\b|罚款|罚金|罚单|处罚|罚息|滞纳金|违约金|逾期费",
    re.I,
)
_UNCERTAIN = re.compile(
    r"\b(?:unknown|unclear|unspecified|whether|not (?:specified|stated|given|mentioned|known|"
    r"provided|established|supported)|(?:cannot|can't) (?:infer|tell|assume|determine|conclude)|"
    r"(?:does|do|did) not (?:say|state|specify|mention|establish|support))\b"
    r"|不确定|未(?:知|说明|给出|提及|规定)|无法(?:判断|确定|推断)|不能(?:判断|断定|推断)|是否",
    re.I,
)
_UNCHANGED = re.compile(
    r"(?:费用|收费(?:方式|规则|标准)?|费率|价格|票价|金额)(?:仍|保持|也|均|都|维持|将)*"
    r"(?:不变|照旧|(?:没有|并未|不曾|未)(?:改变|变化|调整))|\b(?:fees?|prices?|charges?|rates?|pricing)\b"
    r"[^.!?\n]{0,28}\b(?:unchanged|remain(?:s)? the same|did not change)\b", re.I,
)
_SILENCE = re.compile(
    r"未(?:规定|提及|说明|写明|涉及|交代|公布|列出)|没有(?:说明|提及|涉及|写明|规定)"
    r"|\b(?:silent|unspecified|does not (?:mention|specify|state)|not (?:specified|mentioned))\b", re.I,
)


# Preserve the day relative to the event, not just the time on the clock.
_DAY_BEFORE = re.compile(
    r"(?:使用|活动|预约|入场)日?的?前一天[^。！？\n]{0,28}(?:提交|申请)"
    r"|(?:apply|submit|file)\b[^\n.!?]{0,72}\b(?:previous day|day before)\b", re.I,
)
_SAME_DAY = re.compile(
    r"(?:^|[.!?\n]\s*)(?:(?:you|applicants?) (?:must|should|can|may) )?"
    r"(?:submit|file|apply)\b[^\n.!?]{0,70}\bon the day of (?:use|entry|the event)\b"
    r"|(?:^|[。！？\n])\s*(?:请|必须|可以|须|应当|应)?(?:在|于)?(?:使用|活动|入场)(?:日)?当[天日]"
    r"[^，,。！？\n]{0,22}(?:提交申请|申请办理)", re.I,
)
_GROUP_AVG = re.compile(
    r"(?:班|组)(?:共有|有)?[1-9]\d*名(?:学生|学员|成员)[^。！？\n]{0,20}平均分(?:为|是)?\d+(?:\.\d+)?分"
)
_IMPOSSIBLE = re.compile(
    r"(?:无法|不能)(?:直接)?(?:算出|求得|计算|确定)(?:出|其|两班的?)?(?:加权|合并|总体)平均分"
    r"|\b(?:cannot|can't|unable to) (?:directly )?(?:calculate|compute|determine) "
    r"(?:the )?(?:weighted|combined|overall) (?:average|mean)\b", re.I,
)


def _same_day_assertion(text: str) -> bool:
    for match in _SAME_DAY.finditer(text):
        sentence = match[0]
        if re.search(r"不能|不得|禁止|不可|不要|不应|不允许|未能|不再|无需|不必|\b(?:not|never)\b", sentence, re.I):
            continue
        if not re.match(r"\s*(?:[?？]|是错|不对|is (?:wrong|incorrect))", text[match.end():], re.I):
            return True
    return False


def _contradiction(text: str, source: str) -> bool:
    """Flag narrow contradictions for repair. Do not invent an alternative answer."""
    if _DAY_BEFORE.search(source) and not _same_day_assertion(source) and _same_day_assertion(text):
        return True
    # A class size and mean imply its sum. Only use exact, disjoint,
    # comparable groups; this says nothing about a median or individual mark.
    if (_IMPOSSIBLE.search(text) and len(set(_GROUP_AVG.findall(source))) == 2
            and re.search(r"(?:两班|两组)[^。\n]{0,10}均完成同一试卷", source)
            and re.search(r"分组(?:没有交叉|互不重叠)", source)
            and not re.search(r"舍入|四舍五入|约为|估算|取整|缺考|有误|勘误|更正", source)):
        return any(_IMPOSSIBLE.search(s) and not re.search(
            r"若|如果|假设|仅凭|只看|单凭|缺少|错误|[?？]|\b(?:if|without|alone|incorrect)\b", s, re.I,
        ) for s in re.split(r"[。!\n]|(?<!\d)\.(?!\d)", text))
    return False


def _claims_unchanged(sentence: str) -> bool:
    """An uncertainty in one clause does not qualify a later assertion."""
    if sentence.endswith(("?", "？")):
        return False
    for clause in re.split(r"[,，;；]|(?:因此|所以|可见)|\b(?:so|therefore|thus|hence|but)\b", sentence, flags=re.I):
        if not _UNCHANGED.search(clause):
            continue
        if _UNCERTAIN.search(clause) or re.search(
            r"不代表|不表示|并非|不一定|不应|不等于|不能|不意味|未必|错误|误以为|如果|假设|若"
            r"|\b(?:if|suppose|assum\w*|whether|may|might|possibly|incorrect|wrong|mistaken|"
            r"not (?:necessarily|imply|mean|suggest|establish|true|unchanged))\b", clause, re.I
        ):
            continue
        return True
    return False


def unsupported_claim(text: str, evidence: list[dict]) -> bool:
    """Conservative tripwires, never a substitute for a semantic audit."""
    source = "\n".join(c["quote"] for c in evidence)
    if _contradiction(text, source) or lesson_issue(text, evidence):
        return True
    if _SILENCE.search(source) and not any(_claims_unchanged(s) for s in source.splitlines()):
        if any(_claims_unchanged(s) for s in re.findall(r"[^。！？.!?\n]+[?？]?", text)):
            return True
    for sentence in re.split(r"[。！？!?\n;；]|(?<!\d)\.(?!\d)", text):
        if not sentence or _UNCERTAIN.search(sentence):
            continue
        if _SANCTION.search(sentence) and not _SANCTION.search(source):
            return True
    return False


def assemble(
    steps: object, points: list[dict], *, omitted: frozenset[int] = frozenset(),
    line_map: dict[int, int] | None = None,
) -> str | None:
    """Attach each exact quote to its first teaching step, with full coverage."""
    if not isinstance(steps, list) or not 1 <= len(steps) <= 12:
        return None
    by_id = {p["pid"]: p for p in points}
    seen: set[str] = set()
    blocks = []
    for index, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            return None
        text, ids = step.get("text"), step.get("point_ids")
        if (
            not isinstance(text, str) or not text.strip() or len(text) > 4000
            or re.search(r"(?m)^\s*(?:>|~~~|\x60\x60\x60)", text)
            or not isinstance(ids, list) or not ids or len(ids) > len(points)
            or not all(isinstance(key, str) and key in by_id for key in ids)
            or len(ids) != len(set(ids))
        ):
            return None
        if index not in omitted:
            if line_map is not None:
                start = len(("\n\n".join(blocks) + "\n\n").splitlines()) + 1 if blocks else 1
                for offset in range(len(text.strip().splitlines())):
                    line_map[start + offset] = index
            blocks.append(text.strip())
        for key in ids:
            if key not in seen:
                blocks.append("> " + by_id[key]["quote"])
                seen.add(key)
    return "\n\n".join(blocks) if len(seen) == len(points) else None


def _solution_inputs(draft: dict, evidence: dict[str, dict]) -> str:
    return dump_json({
        "evidence": [{"id": key, "quote": value["quote"]} for key, value in evidence.items()],
        "questions": [
            {"index": index, "stem": q["stem"], "options": q["options"]}
            for index, q in enumerate(draft["questions"], 1)
        ],
    })


def _verified_answer(q: dict, solution: dict, evidence: dict[str, dict]) -> dict | None:
    if solution.get("matches") != [q["correct_id"]]:
        return None
    # When the solver provides an option-by-option assessment, never let
    # its aggregate key override a tie, an undecided choice, or missing rows.
    if "option_checks" in solution:
        checks = solution["option_checks"]
        expected = ["fits" if o["id"] == q["correct_id"] else "out" for o in q["options"]]
        if checks != expected:
            return None
    ids = solution.get("point_ids")
    if (not isinstance(ids, list) or not ids or len(ids) > len(evidence)
            or not all(isinstance(k, str) and k in evidence for k in ids)
            or len(ids) != len(set(ids))):
        return None
    support = list(q["evidence"])
    for key in ids:
        if evidence[key] not in support:
            support.append(evidence[key])
    answer = next(o["text"] for o in q["options"] if o["id"] == q["correct_id"])
    if unsupported_claim(answer + "\n" + q["explanation"], support):
        return None
    solved = {**q, "evidence": support}
    if (state_issue(solved) or inconsistent_conclusion(solved)
            or question_issue(solved, list(evidence.values()))):
        return None
    return solved


async def confirm_answers(cfg, draft: dict, points: list[dict]) -> str:
    """Use a separate, key-free request, then compare the complete set of answers."""
    quiz = draft["questions"]
    if not quiz:
        return ""
    evidence = {
        p["pid"]: {k: p[k] for k in ("quote", "source_name", "locator")}
        for p in points
    }
    # A reviewer may have resolved an additional premise in an earlier chapter.
    # Mix it into the evidence pool without identifying which option it supports.
    for q in quiz:
        for ref in q["evidence"]:
            if ref not in evidence.values():
                evidence["prior_" + str(len(evidence))] = ref
    try:
        result = await chat_json(
            cfg, SOLVE_SYSTEM, _solution_inputs(draft, evidence), max_tokens=1200
        )
    except ConfigurationError:
        raise
    except LLMError:
        draft["questions"] = []
        return INTERRUPTED
    rows = result.get("answers")
    if (not isinstance(rows, list) or len(rows) != len(quiz)
            or not all(isinstance(row, dict) and type(row.get("index")) is int for row in rows)
            or {row["index"] for row in rows} != set(range(1, len(quiz) + 1))):
        draft["questions"] = []
        return INCOMPLETE
    indexed = {r["index"]: r for r in rows}
    kept = []
    for i, q in enumerate(quiz, 1):
        verified = _verified_answer(q, indexed[i], evidence)
        if verified:
            kept.append(verified)
    draft["questions"] = kept
    return "" if len(kept) == len(quiz) else "A question lacked a unique, independently supported answer."
