"""Deterministic checks before model-generated chapters reach the study UI.

These checks establish provenance and structural consistency. Entailment, units,
reasoning and the uniqueness of a *semantic* answer need a separate review.
"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from fractions import Fraction

from .derivations import verified_choices, verified_numbers
from .lesson_time import SMALL_NUMBERS, check_times, clock_times, duration_words, strip_clocks, time_facts
from .state_checks import lesson_state
from .lesson_proofs import clause_proof
from .unit_products import unit_products
from .textutil import locate_quote, normalize


def contains_han(text: str) -> bool:
    """Catch Chinese prose leaking into an English guide. The reviewer checks other languages."""
    return bool(re.search(r"[\u3400-\u9fff]", text))


def _text(value: object, limit: int) -> str:
    # Reject malformed and oversized fields. Truncation may change the answer.
    if not isinstance(value, str):
        return ""
    value = normalize(value)
    return value if len(value) <= limit else ""


def _key(value: str) -> str:
    return unicodedata.normalize("NFKC", normalize(value)).casefold()


def _resolve_points(refs: object, points: list[dict]) -> list[dict]:
    if not isinstance(refs, list) or not refs:
        return []
    by_id = {p["pid"]: p for p in points if p.get("pid")}
    selected = []
    for ref in refs:
        # Reject unknown and repeated references rather than hiding an omission.
        if not isinstance(ref, str) or ref not in by_id:
            return []
        selected.append(by_id.pop(ref))
    return selected


def _evidence(item: dict, points: list[dict]) -> list[dict]:
    """Use only source metadata and text from this chapter's accepted points."""
    if "point_ids" in item:
        selected = _resolve_points(item["point_ids"], points)
        if "quote" in item:
            # If both representations are present they must agree.
            quote = item["quote"]
            spans = [{"text": p["quote"]} for p in selected]
            if not isinstance(quote, str) or not locate_quote(quote, spans):
                return []
    else:
        # A legacy response must unambiguously identify a source by its excerpt.
        quote = item.get("quote")
        if not isinstance(quote, str):
            return []
        selected = [p for p in points if locate_quote(quote, [{"text": p["quote"]}])]
        if len(selected) != 1:
            return []
    return [{k: p[k] for k in ("quote", "source_name", "locator")} for p in selected]


def _options(raw: object) -> list[dict]:
    if not isinstance(raw, list) or not 2 <= len(raw) <= 4:
        return []
    options = []
    for candidate in raw:
        if not isinstance(candidate, dict):
            return []
        identifier = _text(candidate.get("id"), 48)
        text = _text(candidate.get("text"), 300)
        if not identifier or not text:
            return []
        options.append({"id": identifier, "text": text})
    for field in ("id", "text"):
        if len({_key(o[field]) for o in options}) != len(options):
            return []
    return options


def _leaks_answer(hint: str, answer: dict) -> bool:
    hint = _key(hint).strip("*'\".。! ")
    if hint in (_key(answer["id"]), _key(answer["text"]).strip("*'\".。! ")):
        return True
    # Match explicit directions without treating "choose a denominator" as A.
    label = re.escape(_key(answer["id"]))
    solution = re.escape(_key(answer["text"]).rstrip(".。"))
    return bool(
        re.search(
            rf"(?:\b(?:answer(?: is)?|choose|select|pick|option)\s*[:=]?\s*(?:option\s+)?"
            rf"|(?:答案(?:是|为)?|选项?|选择)\s*[:=]?\s*)"
            rf"[(\[*]*(?:{label}|{solution})(?=$|[)\]*.,:!?，。！、])",
            hint,
        )
    )


def _question(item: dict, points: list[dict]) -> dict | None:
    kind = item.get("kind", "recall")
    stem = _text(item.get("stem"), 500)
    hint = _text(item.get("hint"), 300)
    explanation = _text(item.get("explanation"), 800)
    if kind not in ("recall", "application") or not stem or not hint or not explanation:
        return None
    options = _options(item.get("options"))
    correct = _text(item.get("correct_id"), 48)
    answer = next((o for o in options if o["id"] == correct), None)
    if not answer or _leaks_answer(hint, answer) or not verified_choices(
        {"stem": stem, "options": options}
    ):
        return None
    evidence = _evidence(item, points)
    if not evidence:
        return None
    # Scenarios can introduce new numbers. A recalled clock time must be in the evidence.
    if kind == "recall" and _times(answer["text"]) - _times(_source_text(evidence)):
        return None
    return {
        "stem": stem,
        "options": options,
        "correct_id": correct,
        "explanation": explanation,
        "hint": hint,
        "kind": kind,
        "evidence": evidence,
        **evidence[0],
    }


def questions(raw_questions: object, points: list[dict]) -> list[dict]:
    """Keep only questions with an accessible key and grounded evidence."""
    if not isinstance(raw_questions, list):
        return []
    ready = []
    stems = set()
    for item in raw_questions:
        if not isinstance(item, dict):
            continue
        question = _question(item, points)
        if not question:
            continue
        stem = _key(question["stem"]).rstrip("?!。. ")
        if not stem or stem in stems:
            continue
        ready.append(question)
        stems.add(stem)
        if len(ready) == 4:
            break
    return ready


def _source_text(points: list[dict]) -> str:
    return "\n".join(point["quote"] for point in points)


def _block_quotes(text: str, expected: set[str]) -> list[str]:
    """Allow wrapped blockquotes, including Markdown's lazy continuation."""
    blocks = []
    pending = []
    # An excerpt pasted inside a fenced example is not a block quotation.
    text = re.sub(r"(?ms)^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1[ \t]*$|\Z)", "", text)
    for line in text.splitlines():
        marked = re.match(r"^ {0,3}>(.*)", line)
        if not marked and (not pending or not line.strip()):
            if pending:
                blocks.append(normalize(" ".join(pending)))
                pending = []
            continue
        pending.append(marked[1] if marked else line)
        quote = normalize(" ".join(pending))
        if quote in expected:
            blocks.append(quote)
            pending = []
    if pending:
        blocks.append(normalize(" ".join(pending)))
    return blocks


# Recognize common conversions in short notes. This is a conservative screen
# for new literal values, not an attempt to check the meaning of a calculation.
_HAN_DIGITS = str.maketrans("零〇一二两三四五六七八九", "001223456789")
_HAN_NUMBER = re.compile(
    r"(?<![这哪那其唯每同之第])[零〇一二两三四五六七八九十]+(?=[点时分秒名人份年月日天元次小时页组])"
)
_INDEX = re.compile(
    r"(?:下标|索引|编号|序号|计数器|标号)(?:等于|为|是|从|自|达到|到达)?[ \t]*"
    r"[零〇一二两三四五六七八九十\d]+(?:[至到][零〇一二两三四五六七八九十\d]+)?"
)
_CONDITION = re.compile(
    r"((?:下标|索引|编号|序号|计数器?|标号|长度|容量|数量|余额|分数|阈值|[a-z_]{1,64})"
    r"[ \t]*(?:等于|不等于|为|小于|大于|达到|到达|变成|[<>=!]{1,2})[ \t]*-?\d+)[ \t]*时"
)
_VALUE = re.compile(r"(?<![a-z\d])(-?(?:\d+\.\d+|\.\d+|\d+))(\s*(?:%|percent\b))?")
_LIST_MARKER = re.compile(
    r"(?im)^[ \t]*(?:#{1,6}\s+)?(?:step\s+|rule\s+|part\s+|chapter\s+|section\s+)?"
    r"(?:\*\*)?\d+(?:[.)、:](?:\*\*)?\s+|、)"
)


def _han_number(m: re.Match) -> str:
    value = m[0].translate(_HAN_DIGITS)
    if "十" not in value:
        return value
    left, _, right = value.partition("十")
    return (left or "1") + (right or "0")


def _index_numbers(m: re.Match) -> str:
    return re.sub(r"[零〇一二两三四五六七八九十]+", _han_number, m[0])


_SLICE = re.compile(
    r"(?<![a-z0-9_])[a-z_][a-z0-9_]*\[[ \t]*-?\d+[ \t]*(?::[ \t]*-?\d+[ \t]*){1,2}\]"
)
_RANGE = re.compile(r"(?<![a-z0-9_])range\([ \t]*-?\d+(?:[ \t]*,[ \t]*-?\d+){1,2}[ \t]*\)")
_BOUNDS = re.compile(r"(?<![\d.])(\d+)\.{2,3}(?=\d+(?!\d)(?!\.\d))")


def _canonical(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"\b([ap])\.m\.", r"\1m", text)
    text = re.sub(r"(?<=\d)[ \t]*(?:percentage[ -]points?\b|个百分点|percent\b)", "%", text)
    text = re.sub(r"(?<=\d)[ \t]+%(?![ \t]*\d)", "%", text)
    # Distinguish integer coordinates in code from times and thousands.
    # A slice with an explicit identifier cannot establish a clock reading.
    text = _SLICE.sub(lambda m: m[0].replace(":", "|"), text)
    text = _RANGE.sub(lambda m: m[0].replace(",", "|"), text)
    # A comma within a properly grouped quantity must not split an equation.
    text = re.sub(r"(?<![\d.])\d{1,3}(?:,\d{3})+(?!\d)", lambda m: m[0].replace(",", ""), text)
    # Treat both ends of a written code range as integers. Never manufacture
    # intermediate indices. Do not reinterpret decimal parts of a calculation.
    text = _BOUNDS.sub(r"\1|", text)
    # 「索引等于 12 时」is a condition, unlike「下午 12 时」.
    text = _INDEX.sub(_index_numbers, text)
    text = _HAN_NUMBER.sub(_han_number, text)
    text = _CONDITION.sub(r"\1 时", text)
    text = duration_words(text)
    text = re.sub(r"(\d{1,2})[点时](\d{1,2})分", lambda m: f"{m[1]}:{m[2]:0>2}", text)
    text = re.sub(r"(\d{1,2})[点时]半", r"\1:30", text)
    text = re.sub(r"(\d+)点(\d+)", r"\1.\2", text)
    text = re.sub(r"(\d{1,2})[点时](?![间段长数差])", r"\1:00", text)
    text = re.sub(r"(?:下午|晚上)\s*((?:0?[1-9]|1[0-2]):\d{2})", r"\1pm", text)
    return re.sub(r"(?<![:\d])(\d{1,2})\s*(am|pm)\b", r"\1:00\2", text)


def _times(text: str) -> set[tuple[int, int]]:
    return clock_times(_canonical(text))


def _numbers(text: str) -> set[Decimal]:
    text = strip_clocks(_canonical(text))
    text = _LIST_MARKER.sub("", text)
    text = re.sub(r"第\s*\d+\s*[章节步项]", "", text)
    return {
        Decimal(value) / 100 if percent else Decimal(value)
        for value, percent in _VALUE.findall(text.replace("−", "-"))
    }


# Source-only counters. Do not treat narrative phrases like "一个例子" as a
# numerical assertion in generated prose.
_COUNT = re.compile(
    r"(?<![第百千万亿零〇一二两三四五六七八九十])"
    r"[零〇一二两三四五六七八九十]+(?=个|笔|箱|件|本|张|单|台|条|积分|升|米)"
)


def _supported_numbers(source: str) -> set[Decimal]:
    supported = _numbers(source)
    supported.update(_numbers(_COUNT.sub(_han_number, source)))
    words = set(re.findall(r"[a-z]+", source.casefold()))
    supported.update(Decimal(i) for i, word in enumerate(SMALL_NUMBERS) if word in words)
    return supported


_ASIDE = re.compile(
    r"(?<![\d=+*/−×÷-])\((?:(?:since|because) )?([0-9.() \t%+*/−×÷-]{1,130}=[0-9. \t%=+-]{1,30})\)"
    r"(?![\d=+*/−×÷-])"
)


def _unwrap(m: re.Match) -> str:
    """Keep internal grouping. Only trim punctuation around a whole calculation."""
    expr = m[1]
    return "|" + expr + "|" if expr.count("(") == expr.count(")") else m[0]


_FACT_REFS = re.compile(r"(?:根据|依据|参照)事实[1-9]\d{0,2}(?:和事实[1-9]\d{0,2})*(?=[,。;:])")


# Subscripts on a weighted mean formula denote groups, not new values.
# Both products must refer to their own group and use a pooled count.
_WEIGHTED = re.compile(
    r"(?:总|合并)?平均分 *= *\( *人数([12]) *[×*] *平均分\1 *\+ *人数([12])"
    r" *[×*] *平均分\2 *\) *[÷/] *总人数(?=$|[.,。);])"
)


def _fact_labels(line: str, size: int) -> str:
    # Narrative fact numbers denote positions, never values. Require every
    # referenced position to exist and keep them out of subsequent arithmetic.
    return _FACT_REFS.sub(
        lambda m: "|" if all(int(i) <= size for i in re.findall(r"\d+", m[0])) else m[0], line
    )


def validate_lesson(
    lesson: str, summary: str, points: list[dict], *, diagnostics: list[dict] | None = None
) -> list[str]:
    """Check provenance and arithmetic, optionally recording text-free locations.

    Numeric diagnostics refer to one-based lines of the original lesson or
    summary, counting empty lines and quotes. They never contain learner text,
    filenames, model responses or literal values. Structural errors continue
    to use the original messages, without inventing a failing line.
    """
    if (
        not all(isinstance(s, str) and s.strip() for s in (lesson, summary))
        or not points
    ):
        return ["A lesson, summary and supporting points are required."]
    issues = []
    expected = {normalize(p["quote"]) for p in points}
    body = set(_block_quotes(lesson, expected))
    if expected - body:
        issues.append("Include each point's complete quote as a Markdown blockquote.")
    if (body | set(_block_quotes(summary, expected))) - expected:
        issues.append("Remove blockquotes that do not match a source excerpt.")

    source = _source_text(points)
    supported = _supported_numbers(source)
    canonical_source = _canonical(source)
    state = lesson_state(points)
    pair = bool(re.search(r"两班[^。]{0,12}同一试卷,分组没有交叉", source.replace("，", ",")))
    product_facts = ([_canonical(p["quote"]) for p in points]
                     if len({(p.get("source_name"), p.get("locator")) for p in points}) == 1 else [])
    proof = clause_proof(product_facts)
    # A single dated notice can span consecutive slides in the same file.
    # The year and the explicit "same year" link are still required.
    if not product_facts and len({p.get("source_name") for p in points}) == 1:
        slides = [re.fullmatch(r"slide ([1-9]\d{0,5})", str(p.get("locator"))) for p in points]
        if all(slides) and all(int(m[1]) == int(slides[0][1]) + i for i, m in enumerate(slides)):
            proof = clause_proof([_canonical(p["quote"]) for p in points], dates_only=True)
    clocks, durations = time_facts(canonical_source)
    previous: set[Decimal | Fraction] = set()
    bad_clock = bad_number = False
    for field, content in (("lesson", lesson), ("summary", summary)):
        for number, line in enumerate(content.splitlines(), 1):
            if not line.strip() or (
                line.lstrip().startswith(">") and normalize(line.lstrip()[1:]) in expected
            ):
                continue
            # Each line is atomic. If a later equality on this line fails,
            # discard its earlier calculations and do not trust them downstream.
            facts = clocks.copy(), durations.copy()
            carry = previous.copy()
            reasons = []
            text = unit_products(_fact_labels(_canonical(line), len(points)), product_facts)
            if pair:
                text = _WEIGHTED.sub(lambda m: "|" if m[1] != m[2] else m[0], text)
            if proof:
                text = proof(text)
            valid, segments = check_times(text, canonical_source, facts=facts)
            if not valid:
                reasons.append("clock_mismatch")
                bad_clock = True
            for values, elapsed in segments:
                values = _ASIDE.sub(_unwrap, _LIST_MARKER.sub("", values))
                if state and (values := state(values)) is None:
                    reasons.append("state_mismatch")
                    bad_number = True
                    break
                if not verified_numbers(values, supported, _numbers, previous=carry, reasons=reasons):
                    bad_number = True
                    break
                if elapsed is not None:
                    carry.add(elapsed)
            if reasons:
                if diagnostics is not None:
                    diagnostics.append({"field": field, "line": number, "code": reasons[0]})
            else:
                clocks, durations = facts
                previous = carry
    if bad_clock:
        issues.append("Check the clock times against the supplied quotes.")
    if bad_number:
        issues.append("Check numerical values and show each exact calculation using the supplied quotes.")
    return issues
