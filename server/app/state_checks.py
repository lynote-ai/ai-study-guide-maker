"""Cross-check closed FIFO and contiguous slice scenarios.

Cache checks need an empty cache, a fixed capacity, eviction of the oldest
write when full and one uninterrupted increasing run of distinct record IDs.
It never changes a key or treats a successful check as semantic approval.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

_ID = r"(?:0|[1-9][0-9]{0,7})"
_SIZE = r"[1-9][0-9]{0,5}"
_CAPACITY = re.compile(
    rf"(?:缓存初始为空,最多(?:可)?(?:存放|容纳)({_SIZE})条记录"
    rf"|(?:an? |the )?(?:initially )?empty cache (?:holds|can hold) (?:up to|at most) ({_SIZE}) records?)"
)
_POLICY = re.compile(
    r"(?:缓存)?满载再写入时,(?:系统)?先(?:移除|淘汰)最早写入的(?:那条)?记录"
    r"|when full, (?:the cache|it) (?:evicts|removes) the oldest record before each (?:new )?write"
)
_RUN = re.compile(
    rf"(?:程序)?按(?:顺)?序写入编号(?:从|为)?({_ID}|一)(?:到|至)({_ID})的(?:不同)?记录"
    rf"|(?:write|insert) (?:distinct )?(?:records|ids) (?:from )?({_ID}|one) (?:to|through) ({_ID}) in order"
)
_NO_OTHER = re.compile(
    r"(?:期间)?(?:没有|无)其他操作|(?:with )?no other operations(?: occur)?"
)
_EVICTED_AT = re.compile(rf"写入第({_SIZE})条(?:记录)?时,缓存中哪条记录会被(?:移除|淘汰)")
_MEMBER = re.compile(
    rf"(?:写入完成后,|最终)缓存中是否(?:包含|有)编号({_ID})的记录"
    rf"|(?:after all writes, |finally, )?does the cache (?:still )?contain record ({_ID})"
)
_OLDEST = re.compile(
    r"(?:写入完成后,|最终)缓存中最早写入的记录(?:编号)?是(?:多少|哪个)"
    r"|(?:after all writes, |finally, )?which record is the oldest in the cache"
)
_RECORD = re.compile(rf"(?:编号|记录|record |id )?({_ID})(?:的记录)?")
# Only explicit affirmative transitions. The write index counts from one;
# the record ID may start at a different value.
_EVICTION = re.compile(
    rf"(?:写入第({_SIZE})条(?:记录)?时|第({_SIZE})条(?:记录)?写入时),?"
    rf"(?:缓存中(?:有|的记录是)[0-9,]+最早(?:的)?是(?:编号)?{_ID},因此)?"
    rf"(?:系统)?(?:先)?(?:移除|淘汰)(?:编号|记录)?({_ID})(?=$|[,。;]|的记录[,。;])"
    rf"|(?:on|at) write ({_SIZE}), (?:the cache |it )?(?:evicts?|removes?) (?:record )?({_ID})(?=$|[.,;])"
)
_OBJECTION = re.compile(
    r"错误|错解|选项|误以为|有人|假如|假设|如果|若|可能|并非|不是|不应|不对|不正确|不成立|不可能|不能|假说|以为|反例|误区"
    r"|['\"“”‘’「」『』]|(?:\b(?:wrong|false|mistake|incorrect|not|never|suppose|assuming|if|would|could|option)\b)"
)


def _normal(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


@dataclass(frozen=True)
class _Cache:
    capacity: int
    first: int
    last: int

    @property
    def oldest(self) -> int:
        return max(self.first, self.last - self.capacity + 1)

    def eviction(self, ordinal: int) -> int | None:
        # At write k, k - capacity records have been evicted, including this one.
        if self.capacity < ordinal <= self.last - self.first + 1:
            return self.first + ordinal - self.capacity - 1
        return None


def _range(match: re.Match) -> tuple[int, int]:
    start, end = (value for value in match.groups() if value is not None)
    return (1 if start in {"一", "one"} else int(start)), int(end)


def _read_cache(evidence: list[dict]) -> _Cache | None:
    # Reject unrecognised evidence rather than ignore exceptions or updates.
    facts = []
    for ref in evidence:
        for sentence in re.split(r"[。.;]", _normal(ref["quote"])):
            if sentence.strip():
                facts.extend(re.split(
                    r",\s*(?=(?:期间)?(?:没有|无)其他操作|(?:with )?no other operations)", sentence.strip()
                ))
    if len(facts) != 4 or not any(_POLICY.fullmatch(s) for s in facts) or not any(
        _NO_OTHER.fullmatch(s) for s in facts
    ):
        return None
    cap = next((m for s in facts if (m := _CAPACITY.fullmatch(s))), None)
    run = next((m for s in facts if (m := _RUN.fullmatch(s))), None)
    if not cap or not run:
        return None
    state = _Cache(int(cap[1] or cap[2]), *_range(run))
    if state.first > state.last:
        return None
    return state


def _scenario(question: dict) -> tuple[_Cache, str] | None:
    evidence = question.get("evidence", [])
    if not evidence or len({(p.get("source_name"), p.get("locator")) for p in evidence}) != 1:
        return None
    state = _read_cache(evidence)
    if not state:
        return None
    stem = _normal(question["stem"]).removesuffix("?")
    # The question may omit premises or restate them, but never substitute
    # a new capacity, access order, or hypothetical write sequence.
    parts = re.split(r"[。.;]\s*", stem, maxsplit=1)
    if len(parts) == 2 and (restated := _CAPACITY.fullmatch(parts[0])):
        if int(restated[1] or restated[2]) != state.capacity:
            return None
        stem = parts[1]
    prefix = _RUN.match(stem)
    if prefix and stem[prefix.end():].startswith((",", ".", "。")):
        if _range(prefix) != (state.first, state.last):
            return None
        stem = stem[prefix.end() + 1:].strip()
    return state, stem


def _wrong_transition(state: _Cache, explanation: str) -> bool:
    for clause in re.split(r"[。;!]|\.(?:\s|$)|(?<=\?)", _normal(explanation)):
        if _OBJECTION.search(clause):
            continue
        for event in _EVICTION.finditer(clause):
            ordinal = int(event[1] or event[2] or event[4])
            if ordinal > state.last - state.first + 1:
                continue
            if state.eviction(ordinal) != int(event[3] or event[5]):
                return True
    return False


def state_issue(q: dict) -> str:
    """Return a repair reason only for contradictions in a recognised exercise."""
    scenario = _scenario(q)
    if not scenario:
        return ""
    state, ask = scenario
    answer = next(
        (_normal(o["text"]).rstrip(".。") for o in q["options"] if o["id"] == q["correct_id"]), ""
    )
    if member := _MEMBER.fullmatch(ask):
        present = state.oldest <= int(member[1] or member[2]) <= state.last
        if answer in ({"否", "no"} if present else {"是", "yes"}):
            return "fifo_key"
    elif _OLDEST.fullmatch(ask):
        if (key := _RECORD.fullmatch(answer)) and int(key[1]) != state.oldest:
            return "fifo_key"
    elif event := _EVICTED_AT.fullmatch(ask):
        if int(event[1]) > state.last - state.first + 1:
            return ""
        if (key := _RECORD.fullmatch(answer)) and int(key[1]) != state.eviction(int(event[1])):
            return "fifo_key"
    else:
        return ""
    return "fifo_explanation" if _wrong_transition(state, q["explanation"]) else ""


# In a lesson the same statement can be shown as either a calculation or
# a state transition. Prove the latter only for single, closed scenarios.
# A matched phrase is masked for the numeric pass, never added to its pool
# of premises. Thus even the next phrase must prove its own use of the value.
_SLICE_START = re.compile(rf"(?:程序)?从(?:下标|索引)({_ID})开始依次向后访问数组")
_SLICE_STOP = re.compile(rf"当(?:下标|索引)等于({_ID})时停止,停止位置不(?:再)?读取")
_SLICE_SIZE = re.compile(rf"(?:原始)?数组共(?:有)?({_SIZE})个元素(?:,未给出元素的值)?")
_FIRST_INDEX = re.compile(r"(?:本例)?数组以(?:下标|索引)(?:零|0)作为第一个位置")
_EN_START = re.compile(rf"read (?:the array )?sequentially from index ({_ID})")
_EN_STOP = re.compile(rf"stop before (?:reading )?index ({_ID})")
_EN_SIZE = re.compile(rf"the zero-based array (?:has|contains) ({_SIZE}) elements")
_INITIAL_JOBS = re.compile(rf"the queue starts with ({_ID}) older jobs(?:, all ahead of later arrivals)?")
_ADDED_JOBS = re.compile(rf"(?:then )?({_ID}) new jobs join at the back(?: of the queue)?")
_DONE_JOBS = re.compile(rf"the worker completes (?:exactly )?({_ID}) jobs in arrival order")
_NO_CANCEL = re.compile(r"there are no cancellations(?: and no durations are recorded)?")
_LOG = re.compile(r"日志只列出了记录编号和写入先后,不含记录大小")
_CONDITIONAL = re.compile(
    r"假设|如果|假如|若|可能|并非|误区|并不|错误|不是|反例|不正确|不能|不会|[\u201c\u201d\"?]"
    r"|\b(?:if|wrong|false|suppose|assuming|hypothetical|could|would|incorrect|instead|never)\b"
)


def _facts(facts: list[str], *patterns: re.Pattern) -> tuple[int, ...] | None:
    """Require exactly one occurrence of each fact and no exceptions."""
    if len(facts) != len(patterns):
        return None
    remaining = facts.copy()
    found = []
    for pattern in patterns:
        match = next((m for fact in remaining if (m := pattern.fullmatch(fact))), None)
        if match is None:
            return None
        remaining.remove(match[0])
        found.extend(int(v) for v in match.groups())
    return tuple(found)


def _slice_rules(start: int, stop: int) -> list[str]:
    # Preserve the distinction between the last read and the excluded stop.
    last, count = stop - 1, stop - start
    span = rf"(?:从(?:下标|索引)|访问的(?:下标|索引)范围是){start}(?:到|至)(?:下标|索引)?{last}"
    limits = rf"(?:\(不(?:包)?含{stop}\)|\(包含{start}(?:和{last}|,不包含{stop})\)|的元素)?"
    length = rf"(?:共{count}个元素|长度为{stop}减{start}等于{count}个元素)"
    # An inclusive count equation may use the unit increment even when 1
    # is absent from the source. Match every operand and the entire result.
    equation = rf"(?:\|{last} *- *{start} *\+ *1 *= *{count}\|)?"
    return [
        rf"{span}{limits},?{length}{equation}",
        rf"(?:访问|读取)的(?:下标|索引)范围(?:是|为):? *从?{start}[至到]{last}\(包含(?:两端)?\)",
        r"(?:访问|读取)的(?:下标|索引)范围(?:是|为):? *"
        r"\[起始(?:下标|索引), *停止(?:下标|索引) *[-−] *1\]",
        rf"最后(?:一个)?(?:被)?读取的(?:下标|索引)(?:是|为){last}",
        rf"(?:从)?(?:起始)?(?:下标|索引){start}(?:开始)?(?:到|至)(?:结束)?(?:下标|索引){last}"
        rf"(?:结束)?\(包含两端\),长度(?:为|是)(?:{last} *- *{start} *\+ *1 *= *{count}"
        rf"|结束下标减起始下标加1,即{count}个元素)",
        rf"从起始下标{start}到停止下标{stop}\(不(?:包)?含{stop}\),?共{count}个元素",
        rf"(?:数组)?片段的?长度(?:是|为){count}个元素",
        rf"\b(?:read )?indices {start} through {last}, {count} elements(?: in total)?\b",
        rf"\bthe slice (?:has|contains) {count} elements\b",
    ]


def _job_rules(older: int, added: int, done: int) -> list[str]:
    # For now only the case where all older work has actually been served.
    total = older + added
    served, remaining = done - older, total - done
    return [
        rf"\b{added} new jobs (?:join(?: at the back)?(?: \(p[0-9]+\))?, making|for) {total} (?:jobs )?total\b",
        rf"\bthe worker completes {served} of the {added} new jobs\b",
        rf"\bthen {served} of the new jobs\b",
        rf"\bthat leaves {served} new jobs completed\b",
        rf"\bthe next {served} jobs completed are from the {added} new jobs\b",
        rf"\bthe (?:last )?{remaining} new jobs that were not completed\b",
        rf"\bthe remaining queue has {remaining} new jobs\b",
        *([rf"\b{done} is less than {total}\b"] if done < total else []),
        rf"\b{older} older jobs followed by {added} new(?:er)? jobs, for a total of {total} jobs\b",
        rf"\b(?:completes? |completed )(?:the next )?{served} (?:of the new jobs|jobs from the newer group)\b",
        rf"\bthe next {served} completions remove the first {served} of the {added} new jobs\b",
        rf"\bthe remaining jobs are the last {remaining} (?:new jobs )?that joined\b",
        rf"\bthose {remaining} are (?:all from the {added} new jobs|the last to join)\b",
        rf"\b{served} of the new jobs were completed and {remaining} remain\b",
        rf"\b{added} new(?:er)? jobs minus the {served} that were completed leaves {remaining} new(?:er)? jobs\b",
        rf"\bafter {done} completions,? (?:so )?{remaining} remain\b",
        rf"\bcomplete {done} jobs in arrival order, so {remaining} remain\b",
        rf"\bthe remaining {served} completed jobs come from the new jobs,"
        rf" leaving {remaining} new jobs (?:still )?in the queue\b",
        rf"(?<![\w.+*/=-]){remaining} new jobs remain\b",
    ]


def _cache_rules(state: _Cache) -> list[str]:
    # Chinese ordinal references and IDs coincide only on a run starting at 1.
    first, last, size = state.oldest, state.last, state.capacity
    return [
        rf"最终(?:缓存中)?保留(?:的是)?第{first}至第{last}条记录(?:,共{size}条)?",
        rf"最终缓存中保留的记录是编号{first}到{last},共{size}条",
        rf"最终(?:缓存中?)?保留(?:的是)?最后(?:写入的)?{size}条记录"
        rf"(?:\(编号{first}到{last}\)|,即编号{first}[到至]{last})",
        rf"写入第{size+1}至{last}条时,每次先移除当前缓存中最早写入的记录,再写入新记录",
        rf"写入{last}条记录后,前{last-size}条被依次移除",
    ]


_WRITE = re.compile(
    rf"(?:写入第({_SIZE})条(?:记录)?时|第({_SIZE})条(?:记录)?写入时),?"
    rf"(?:第({_SIZE})条(?:记录)?被(?:移除|淘汰)|"
    rf"(?:缓存已满,)?(?:会)?(?:先)?(?:移除|淘汰)(?:当前)?(?:最早(?:写入)?的)?"
    rf"(?:第({_SIZE})条(?:记录)?|记录\(即编号({_SIZE})\),然后写入(?:编号)?({_SIZE})))"
    rf"(?=$|[。;,])"
)


# When the author lists the cache, check the entire sequence, not just
# the eviction. The ordinal, ID, length, order and duplicates all matter.
_IDS = rf"{_ID}(?:,{_ID}){{0,127}}"
_SNAPSHOT = rf"(?:\{{{_IDS}\}}|{_IDS})"
_EVENT = re.compile(
    rf"写入第(?P<n>{_SIZE})条(?:记录)?(?:\(编号(?P<label>{_ID})\))?时,"
    rf"(?:缓存已满(?:\((?:已有)?(?P<size>{_SIZE})条(?:记录)?\))?,)?(?:因此)?"
    rf"(?:(?:先)?移除最早写入的记录\(编号(?P<id>{_ID})\)"
    rf"|(?:缓存中)?最早(?:写入)?的是第(?P<ordinal>{_SIZE})条(?:记录)?,(?:它)?被移除)"
    rf"(?:,再写入编号(?P<insert>{_ID}))?"
    rf"(?:[。,](?:此时)?缓存(?:中的记录为|变为|包含):?(?P<state>{_SNAPSHOT}))?(?=$|[。;])"
)
_FINAL = re.compile(rf"最终缓存中(?:保留)?的记录编号为:?(?P<state>{_SNAPSHOT})(?=$|[。;])")


def _snapshots(text: str, cache: _Cache) -> str | None:
    def accurate(ids: str, last: int) -> bool:
        # The grammar bounds length. Never materialize a range from an
        # untrusted source's capacity or last ID.
        seq = ids.strip("{}").split(",")
        return len(seq) == cache.capacity and all(
            int(x) == last - len(seq) + j for j, x in enumerate(seq, 1)
        )

    for m in _EVENT.finditer(text):
        n = int(m["n"])
        if (cache.eviction(n) != int(m["id"] or m["ordinal"])
                or (m["label"] and int(m["label"]) != n)
                or (m["insert"] and int(m["insert"]) != n)
                or (m["size"] and int(m["size"]) != cache.capacity)
                or (m["state"] and not accurate(m["state"], n))):
            return None
    if any(not accurate(m["state"], cache.last) for m in _FINAL.finditer(text)):
        return None
    return _FINAL.sub("|", _EVENT.sub("|", text))


@dataclass(frozen=True)
class Slice:
    start: int
    stop: int
    size: int


@dataclass(frozen=True)
class Jobs:
    older: int
    added: int
    done: int


def lesson_case(points: list[dict], *, for_example: bool = False) -> Slice | Jobs | _Cache | None:
    """Read one closed problem. Examples can derive further states with
    explicit arithmetic, while the prose validator only masks known forms.
    """
    if not points:
        return None
    split = len({(p.get("source_name"), p.get("locator")) for p in points}) != 1
    if split:
        # Follow an explicit sequence across adjacent slides of the same
        # deck, never across files, unrelated ranges or interrupted runs.
        slides = [re.fullmatch(r"slide ([1-9]\d{0,5})", str(p.get("locator"))) for p in points]
        if (not all(slides) or len({p.get("source_name") for p in points}) != 1
                or any(int(m[1]) != int(slides[0][1]) + i for i, m in enumerate(slides))):
            return None
    facts = [s.strip() for p in points for s in re.split(r"[。.;]", _normal(p["quote"])) if s.strip()]
    bounds = (_facts(facts, _FIRST_INDEX, _SLICE_START, _SLICE_STOP, _SLICE_SIZE)
              or _facts(facts, _EN_START, _EN_STOP, _EN_SIZE))
    if bounds:
        start, stop, size = bounds
        if not start < stop <= size or (split and not for_example):
            return None
        return Slice(*bounds)

    jobs = _facts(facts, _INITIAL_JOBS, _ADDED_JOBS, _DONE_JOBS, _NO_CANCEL)
    if jobs:
        older, added, done = jobs
        if split and not (facts[0].startswith("the queue starts") and facts[1].startswith("then ")):
            return None
        if done > older + added or (done < older and not for_example):
            return None
        return Jobs(*jobs)

    evidence = [p for p in points if not _LOG.fullmatch(_normal(p["quote"]).rstrip("。."))]
    if split and not for_example:
        return None
    cache = _read_cache(evidence)
    if for_example:
        return cache
    return cache if cache and cache.first == 1 and cache.last > cache.capacity else None


def lesson_state(points: list[dict]) -> Callable[[str], str | None] | None:
    """Build a scoped prose check from a single unambiguous source location."""
    case = lesson_case(points)
    if case is None:
        return None
    jobs = cache = None
    if isinstance(case, Slice):
        rules = _slice_rules(case.start, case.stop)
    elif isinstance(case, Jobs):
        jobs = case
        rules = _job_rules(case.older, case.added, case.done)
    else:
        cache = case
        rules = _cache_rules(cache)

    proven = re.compile("(?:" + "|".join(rules) + r")(?=$|[\s。,;.|)])")

    def mask(m: re.Match) -> str:
        # Keep equations intact, e.g. "7 - 4 = 3 new jobs remain".
        # The arithmetic checker must verify the result, including its sign.
        if m[0][0].isdigit() and m.string[:m.start()].rstrip().endswith(tuple("+-*/=")):
            return m[0]
        return "|"

    def check(text: str) -> str | None:
        if jobs and re.search(
            r"\b(?:if durations were recorded,? you would need|assumes? no cancellations and no durations"
            r"|subtract (?:the )?(?:number of )?completions from (?:the )?(?:total )?jobs that were ahead)\b", text
        ):
            return None
        # The invariant “when full, remove the oldest” may precede
        # an unconditional statement of the final state.
        guard = text.replace("若缓存已满则移除最早写入的记录", "") if cache else text
        if _CONDITIONAL.search(guard):
            return text
        if cache:
            text = _snapshots(text, cache)
            if text is None:
                return None
            for m in _WRITE.finditer(text):
                ordinal = int(m[1] or m[2])
                if cache.eviction(ordinal) != int(m[3] or m[4] or m[5]) or (m[6] and int(m[6]) != ordinal):
                    return None
            text = _WRITE.sub("|", text)
        return proven.sub(mask, text)

    return check
