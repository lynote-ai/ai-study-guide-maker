"""Suggest additional verbatim premises before the two independent reviews.

A quantity or a shared noun alone does not identify a rule. Look for an
explicit scope, named definition, bound or disclosure in a short passage.
These suggestions never certify the answer or the explanation.
"""

from __future__ import annotations

import re
import unicodedata

from .lesson_time import duration_words


_FIELDS = ("quote", "source_name", "locator")
_CONDITIONAL = re.compile(
    r"\b(?:if|unless|except|assume|assuming|suppose|hypothetical|draft|superseded|retracted|"
    r"incorrect|obsolete|erroneous|formerly|outdated)\b|[?？]|假如|假设|如果|除非|例外|草案|作废|撤回|误载"
)
_SCOPE = re.compile(
    r"\b(?:[a-z]{3,} [a-z]{3,} only|fixed (?:fee|cost|charge)s?)\b"
    r"|固定(?:费用|成本|支出|开销)"
)
_TERM = re.compile(
    r"\b([a-z]{3,} [a-z]{3,}) (?:equals|denotes|indicates|is defined as|is calculated as)\b"
)
_SILENCE = re.compile(
    r"(?:没有|未)(?:说明|提及|给出|列出|披露|公布|记载|记录)([\u4e00-\u9fff]{4,8})(?=[,。;.]|$)"
    r"|([\u4e00-\u9fff]{4})(?:未知|不详|未(?:披露|公布|说明)(?=[,。;.]|$))"
)
_SILENCE_EN = re.compile(
    r"\b(?:lack of|no mention of|no record of|gives? no|reports? no|lists? no)"
    r" (?:an? |the )?([a-z]{3,} [a-z]{3,}?)(?:s)?(?=[.,;]|$| (?:is|does|has|was)\b)"
)
_NEGATED = re.compile(
    r"\b(?:not|never|cannot|isn't|no fixed|no maximum)\b|并非|不再|取消了|免收|未收取|不收取|不计入"
)
_CAP = re.compile(
    r"\b(?:at most|no more than|a maximum of|maximum|up to) (\d{1,4}) (hours?|minutes?)\b"
    r"|(?:至多|最多|不超过|上限为)(\d{1,4})(小时|分钟)"
)


def _normalize(text: str) -> str:
    text = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    text = re.sub(r"(?<=\w)-(?=hours?\b|minutes?\b)", " ", text)
    return duration_words(text.replace("缘由", "原因"))


def _signals(text: str) -> set[tuple[str, str]]:
    signals = {("unknown", s) for s in _SILENCE_EN.findall(text)}
    signals.update(("unknown", a or b) for a, b in _SILENCE.findall(text))
    for sentence in re.split(r"[。;!?]|(?<!\d)\.(?!\d)", text):
        if _NEGATED.search(sentence):
            continue
        signals.update(("scope", s) for s in _SCOPE.findall(sentence))
        for a, b, c, d in _CAP.findall(sentence):
            signals.add(("cap", (a or c) + (b or d).rstrip("s")))
    return signals


_YEAR = re.compile(r"(?<!\d)[12]\d{3}(?=年)|\b(?:in|during|dated) [12]\d{3}\b")
_RELATIVE = re.compile(r"同年|\b(?:the |that )?same year\b")
_GROUPS = re.compile(r"合并(?:后|的|后的)?(?:平均|均值)|加权平均|\b(?:combined|weighted|pooled) (?:mean|average)")
_SEPARATE = re.compile(r"没有交叉|互不重叠|没有重叠|\b(?:disjoint|non.overlapping|no overlap)\b")
_SAME_MEASURE = re.compile(r"同一(?:份|套|张)?(?:试卷|测验|考试)|\bsame (?:test|assessment|exam)\b")
_INSTITUTION = re.compile(r"([\u4e00-\u9fff]{2,12}?)(书院|学院|学校|图书馆|博物馆)")
_QUEUE = re.compile(r"\b(?:queue|fifo)\b|队列|先进先出")
_REMAIN = re.compile(r"\b(?:remain(?:s|ing)?|left|still queued)\b|剩余|还剩|余下")
_NO_CANCEL = re.compile(
    r"\b(?:no cancellations|without (?:any )?cancellations|no (?:jobs|tasks) (?:are|were) cancel+ed)\b"
    r"|没有(?:任何)?取消|(?:任务|作业)均?未被取消"
)
_LIMIT_CHANGE = re.compile(
    r"(?:通知|新规|修订|更正)[^,。;]{0,6}(?:仅|只)(?:将|把)?"
    r"([\u4e00-\u9fff]{2,10}?)(?:小组|人员|学生)?的?(门槛|最低人数|上限|限额)(降|减|提|增)"
)


def _named_context(quotes: list[str], local: list[str], prose: str, hits: list[set]) -> None:
    """Resolve an explicit institutional reference only when its name is unique."""
    for kind in set(re.findall(r"[本该此](书院|学院|学校|图书馆|博物馆)", "\n".join(local))):
        names = []
        for i, quote in enumerate(quotes):
            for prefix, noun in _INSTITUTION.findall(quote):
                name = prefix.rsplit("的", 1)[-1]
                if noun == kind and len(name) >= 2 and not name.endswith(
                    ("其他", "其它", "各地", "所有", "不同", "一所", "一座", "这所", "该", "本", "此")
                ):
                    names.append((i, name + noun))
        if len(names) == 1:
            i, name = names[0]
            if (name in prose and name not in local[i] and re.search("[本该此]" + kind, local[i])
                    and not re.search(r"并非|不是|无关|不含|排除", quotes[i])):
                hits[i].add(("antecedent", kind))


def _local_rules(quote: str, stem: str, explanation: str, cited: str) -> set[tuple[str, str]]:
    """Require both a relevant use and an explicit rule, not a matching number."""
    hits = set()
    prose = stem + "\n" + explanation
    if (_QUEUE.search(prose) and _REMAIN.search(prose)
            and re.search(r"\b(?:queue|jobs|tasks)\b|任务|作业", cited)
            and _NO_CANCEL.search(quote) and not _NO_CANCEL.search(stem + "\n" + cited)
            and not _NEGATED.search(quote)):
        hits.add(("premise", "no_cancellation"))
    if (re.search(r"(?:总平均分|合并后的总均分)", prose)
            and re.search(r"(?:各班|两班|分组|各组|两组)", cited + "\n" + prose)
            and _SEPARATE.search(quote) and _SAME_MEASURE.search(quote)):
        hits.add(("premise", "comparable_groups"))
    if (re.search(r"\b(?:revenue|receipts? total)\b", stem)
            and re.search(r"\bpaid\b", cited) and re.search(r"\bpaid\b", prose)
            and re.search(r"\b(?:receipts? report|sales report) (?:counts|includes) paid items only\b", quote)
            and not _NEGATED.search(quote)):
        hits.add(("premise", "paid_only"))
    # A statement that the other group was unaffected alone does not
    # require the entire amendment. Look for the named change itself.
    if re.search(r"(?:通知|新规|修订|更正)[^,。;]{0,8}(?:仅|只)", explanation):
        for group, limit, direction in _LIMIT_CHANGE.findall(quote):
            if (group in explanation and limit in explanation and direction in explanation
                    and not re.search(r"并非|并未|未曾|没有|不再|取消", quote)):
                hits.add(("premise", "limited_revision"))
    return hits


def _context_signals(quote: str, explanation: str, cited: str) -> set[tuple[str, str]]:
    """Only resolve unambiguous context within a passage, never a new fact."""
    hits = set()
    if (_RELATIVE.search(cited) and not _YEAR.search(cited)
            and len(_YEAR.findall(quote)) == 1):
        hits.add(("antecedent", "year"))
    if _GROUPS.search(explanation) and _SEPARATE.search(quote) and _SAME_MEASURE.search(quote):
        hits.add(("premise", "comparable_groups"))
    # Keeping a same-day observation together and measuring the elapsed
    # time between observations are different rules, often in different lines.
    if re.search(r"同一?天|同日", explanation) and re.search(r"同一?天|同日", quote):
        if re.search(r"一组|分组|配对", explanation) and re.search(r"一组|分组|配对", quote):
            hits.add(("premise", "day_grouping"))
    if re.search(r"(?:未|没有|不)(?:被)?(?:保留|保存)|(?:结果|成绩)未被保存", explanation):
        if (re.search(r"(?:测验|考试)(?:结果|成绩)", explanation)
                and re.search(r"(?:未|没有|不)(?:保留|保存)[^。]{0,8}(?:测验|考试)(?:结果|成绩)", quote)):
            hits.add(("premise", "missing_results"))
    if (re.search(r"分类|重分类|更正类别", explanation)
            and re.search(r"(?:勘误|复核|更正|改判|纠正)", explanation)
            and re.search(r"(?:由|从)[^，。]{1,12}(?:改为|改判为|调整为)", quote)):
        hits.add(("premise", "reclassification"))
    return hits


def _matches(quote: str, prose: str, wanted: set[tuple[str, str]]) -> set[tuple[str, str]]:
    signals = _signals(quote) & wanted
    # A worked comparison may use a second definition even if the
    # question asks only about the first. Require a unique local rule.
    if not _NEGATED.search(quote):
        for concept in re.findall(r"\b([a-z]{3,} [a-z]{3,}) uses? (?:the )?[^.;]{1,48} as (?:its |the )?denominator\b", quote):
            if re.search(r"\b" + re.escape(concept) + r"\b", prose):
                signals.add(("denominator", concept))
    # A named concept may appear in the question while its particular
    # case appears only in the solution. Preserve both definitions.
    if _NEGATED.search(quote):
        return signals
    for term in _TERM.findall(quote):
        if term.split()[0] in {"the", "its", "our", "any", "one", "this", "that", "each"}:
            continue
        if re.search(r"\b" + re.escape(term) + r"\b", prose):
            signals.add(("definition", term))
    return signals


def cite_missing_premise(q: dict, points: list[dict]) -> dict:
    """Append at most two unique, local, already grounded references.

    Preserve author order and the first legacy reference. Never pull in a
    different document, a passage from a later section or model-authored text.
    When multiple quotes match a signal, leave the choice to the reviewer.
    """
    current = q.get("evidence")
    if not current or not 2 <= len(points) <= 8:
        return q
    if any(not isinstance(p.get(k), str) or not p[k].strip() for p in points for k in _FIELDS):
        return q
    refs = [{k: p[k] for k in _FIELDS} for p in points]
    if any(r not in refs for r in current):
        return q
    # A shared filename alone is insufficient when several uploads have that name.
    names = {r["source_name"] for r in current}
    if any(len({p.get("material_id") for p in points if p["source_name"] == name}) > 1
           for name in names):
        return q
    stem, explanation = _normalize(q["stem"]), _normalize(q["explanation"])
    quotes = [_normalize(r["quote"]) for r in refs]
    wanted = _signals(explanation)
    hits = [_matches(quote, stem + "\n" + explanation, wanted) for quote in quotes]
    context = "\n".join(_normalize(r["quote"]) for r in current)
    local = [
        "\n".join(_normalize(r["quote"]) for r in current
                  if r["source_name"] == ref["source_name"] and r["locator"] == ref["locator"])
        for ref in refs
    ]
    for quote, signals, nearby in zip(quotes, hits, local, strict=True):
        signals.update(_context_signals(quote, explanation, context))
        signals.update(_local_rules(quote, stem, explanation, nearby))
    _named_context(quotes, local, stem + "\n" + explanation, hits)
    cited = {(r["source_name"], r["locator"]) for r in current}
    extras = []
    for ref, quote, terms in zip(refs, quotes, hits):
        location = (ref["source_name"], ref["locator"])
        if ref in current or location not in cited or _CONDITIONAL.search(quote):
            continue
        if any(sum(term in row for row in hits) == 1 for term in terms):
            extras.append(ref)
    if not 1 <= len(extras) <= 2:
        return q
    return {**q, "evidence": [*current, *extras]}
