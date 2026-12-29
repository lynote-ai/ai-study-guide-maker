"""Reject specific unsupported inferences before asking for a new exercise.

These checks can veto an item, never authorize an answer. Unsupported languages
and unrecognized cases still go through the reviewer and independent solver.
"""
from __future__ import annotations

import re

from .contribution import reversed_contribution, worked_contribution
from .cost_checks import cost_issue, lesson_cost_issue
from .record_scope import record_issue, record_question_issue
from .tariff_scope import inferred_rounding


def _has(pattern: str, s: str) -> bool:
    return bool(re.search(pattern, s, re.I))


_PROTECTED = re.compile(
    r"未必|并非|不一定|不能|不可|不应|无从|不代表|不意味|无法|是否|假设|假如|如果|未说明是否|错误|误以为"
    r"|\b(?:if|suppose|assuming|assume|whether|unclear|unknown|cannot (?:tell|infer|conclude|assume|know|determine)"
    r"|do(?:es)? not (?:imply|mean|establish|guarantee)|not necessarily|incorrect|mistake|wrong)\b", re.I
)
_NO_ROUNDING = re.compile(
    r"\bno rounding (?:rule|policy)|rounding (?:rule |policy )?(?:is )?(?:not (?:specified|stated)|unspecified)"
    r"|(?:未|没有)(?:给出|说明|提供|明确|规定)?(?:零头|不足|取整|舍入)", re.I
)
_PARTIAL_CHARGE = re.compile(
    r"\bpartial (?:half[- ]?)?(?:hours?|minutes?|periods?|intervals?|units?) "
    r"(?:(?:cannot|must not|may not|will not|should not|can't|won't) (?:be )?(?:billed|charged)"
    r"|(?:are|is) (?:free|not (?:charged|billed)|ignored|rounded (?:up|down)))\b"
    r"|\b(?:cannot|must not|may not|do not) (?:bill|charge)(?: for)? partial\b"
    r"|\bonly (?:full|complete) (?:half[- ]?)?(?:hours?|minutes?|periods?|intervals?) (?:are|can be) (?:counted|billed|charged)\b"
    r"|(?:不足|零头|剩余的).{0,12}(?:不(?:能|可|得|用|必)?(?:收|计)费|免费|一律舍去)", re.I
)


def unsupported_tariff(text: str, source: str) -> bool:
    """A missing rounding policy establishes neither a waiver nor a prohibition."""
    if inferred_rounding(text, source):
        return True
    if not _NO_ROUNDING.search(source) or _PARTIAL_CHARGE.search(source):
        return False
    for sentence in re.findall(r"[^。！？.!?\n]+[?？]?", text):
        if sentence.endswith(("?", "？")):
            continue
        for hit in _PARTIAL_CHARGE.finditer(sentence):
            left = re.split(r"[,，;；:]|\b(?:so|therefore|hence|but)\b|因此|所以", sentence[:hit.start()], flags=re.I)[-1]
            # A rejected distractor is not an affirmative tariff rule.
            if (re.search(r"\b(?:option|choice) [a-z] assumes (?:that )?(?:the )?$", left, re.I)
                    and re.match(r"\s*,?\s*(?:which|but (?:this|that)) is (?:not stated|unsupported)\s*$",
                                 sentence[hit.end():], re.I)):
                continue
            if (not _PROTECTED.search(left)
                    and not re.search(r"假设|如果|要是|\b(?:if|suppose|assuming)\b", sentence[:hit.start()], re.I)
                    and not re.search(r"是错|不成立|is (?:incorrect|wrong)", sentence[hit.end():], re.I)):
                return True
    return False


def claim_issue(text: str, source: str, *, stem: str = "") -> str:
    """Check positive claims only. Preserve uncertainty and explicit exceptions."""
    scope = source + "\n" + stem if stem else source
    if issue := record_issue(text, scope):
        return issue
    # Unknown monetary cost and a rate based on item counts are
    # different dimensions. Do not invent an undefined adjusted rate.
    if (_has(r"合格|不合格", scope) and _has(r"(?:没有|未)(?:披露|说明|列出)返工费用", scope)
            and _has(r"(?:包含|计入|扣除)(?:返工)?(?:成本|费用)的合格率", text)
            and not _has(r"(?:包含|计入|扣除)(?:返工)?(?:成本|费用)的合格率", scope)
            and not _has(r"未定义|没有定义|误以为|错误|假设|不存在|不应引入", text)):
        return "undefined_adjustment"
    if _interval_claim(text, scope):
        return "instant_as_interval"
    if unsupported_tariff(text, scope):
        return "unstated_rounding"
    missing_size = r"不含记录大小|未(?:列出|记录|说明)记录大小|\b(?:no record sizes?|record sizes? (?:were |are )?not (?:given|recorded))\b"
    same_size = (r"(?:所有|每条|各)记录(?:的?大小|(?:在缓存中)?占用的?空间)(?:都|均)?(?:相同|一样|相等)"
                 r"|\ball records (?:have|are|occupy) (?:the )?same (?:size|space)\b")
    silent = (r"(?:未|没有)(?:明确)?(?:说明|提及|列出|公布)(?:收费方式|费用|收费标准)"
              r"|\b(?:no (?:fee|payment) information|(?:fees?|payment methods?) (?:are |were )?not specified)\b")
    unrelated = (r"(?:收费方式|费用|收费标准|收费)(?:与(?:申请|预约)资格无关|不影响(?:申请资格|能否预约|预约资格))"
                 r"|\b(?:fees?|payment methods?) (?:do|does) not affect eligibility\b")
    for absent, asserted, reason in ((missing_size, same_size, "unstated_record_size"),
                                     (silent, unrelated, "unstated_eligibility_rule")):
        if not _has(absent, source) or _has(asserted, source):
            continue
        for sentence in re.findall(r'[^。！？.!?\n]+[?？]?', text):
            if _has(asserted, sentence) and not _has(
                r"未必|不一定|是否|假设|如果|不能|不可|无法|并非|并不|不代表|不应|不意味着|误以为|错误"
                r"|\b(?:not|if|assume|whether|cannot|wrong|unknown|unsure|unclear|assumption)\b(?! affect)", sentence
            ) and not sentence.endswith(("?", "？")):
                return reason
    return ""


def _forced_duration(text: str, source: str) -> bool:
    """Closing minus a maximum bounds the start of a full session only."""
    if not (_has(r"\b(?:at most|up to|no more than)\b", source)
            and _has(r"\b(?:closing|closes)\b", source)):
        return False
    if _has(r"\b(?:latest start|start by|last admission|minimum duration|fixed duration|lasts exactly)\b", source):
        return False
    for paragraph in text.splitlines():
        if _has(r"\b(?:full|entire|exactly|if|assuming|suppose|to use|to book|only when|cannot|"
                r"do not subtract|incorrect|wrong|not true)\b", paragraph):
            continue
        if _has(r"\b(?:determine|calculate|find) the latest (?:possible )?start time (?:and cost,? )?"
                r"(?:by )?combine (?:the )?maximum (?:booking )?duration", paragraph):
            return True
        if _has(r"\blatest (?:(?:possible|allowable|permitted) )?start(?: time)? (?:is (?:the )?closing time "
                r"minus (?:the )?maximum duration|subtract (?:the )?maximum duration from (?:the )?closing time)",
                re.sub(r",\s*", " ", paragraph)):
            return True
    return False


def _missing_group_claim(text: str, source: str) -> bool:
    """A missing subgroup affects the total. Its outcome is not the whole numerator."""
    if not _has(r"\bno (?:test |exam )?results? for (?:the )?non[- ]?(?:attendees|participants)\b"
                r"|未记录未(?:参训|参加)者的(?:成绩|结果)",source):
        return False
    normalized = " ".join(text.casefold().split())
    for part in re.split(r"(?<!\d)\.|\.(?!\d)|[。!！\n]",normalized):
        if re.search(r"whether|may (?:be|differ)|might|not necessarily|cannot (?:say|infer|conclude)"
                     r"|(?:could|can) be different|是否|不一定|未必|不能断言",part):
            continue
        if re.search(r"(?:conditional|subgroup) (?:share|rate|percentage)(?: \([^)]{1,50}\))? "
                     r"(?:is different from|must differ from|cannot equal) (?:what )?(?:the )?"
                     r"(?:overall (?:rate|share|percentage)|(?:share|rate) of all (?:participants|respondents))"
                     r"|(?:参训者|参加者)的?通过率(?:一定|必定|必然)(?:不同于|不等于)总体通过率",part):
            return True
        if (re.search(r"\b(?:overall (?:pass )?(?:rate|share)|(?:share|rate) of all (?:participants|respondents))\b",part)
                and re.search(r"\bnumerator (?:is (?:only |just )?|\()(?:the (?:number|count) of )?"
                              r"(?:passes|successes) among (?:the )?non[- ]?(?:attendees|participants)"
                              r"(?:\)|$|,)",part)):
            return True
        if re.search(r"(?:总体|全体).{0,12}通过率的?分子(?:就是|仅为|只包括)未(?:参训|参加)者的?通过人数",part):
            return True
    return False


def _interval_claim(text: str, source: str) -> bool:
    """A sample at one instant does not establish an integral over time."""
    if not (_has("时点|时刻", source) and _has("读数|测量值", source)):
        return False
    if _has("累计|累积|整段|总量|全程|整个|期间|每小时的|小时内|时段内", source):
        return False
    for line in re.split(r"[。！？\n]|[,，](?=并非|而非|而不是)", text):
        if _PROTECTED.search(line) or _has("不能|未必|并不|不一定|不足以|是否|或许|可能|不等于|不表示", line):
            continue
        if _has(r"(?:表示|意味|说明|表明|证明)[^。]{0,22}(?:累计|累积|"
                r"(?:该|这|整个|本|每)(?:一|个)?(?:小时|时段|期间|区间)(?:内)?(?:没有|无|.{1,10}为零))", line):
            return True
    return False


def lesson_issue(text: str, points: list[dict]) -> str:
    source = "\n".join(p["quote"] for p in points)
    if reversed_contribution(text):
        return "threshold_confusion"
    if (re.search(r"(?:无法|不能|没法)(?:直接|准确)?(?:推算|计算|确定|求出)(?:出)?"
                  r"(?:收支相抵|收支平衡|盈亏平衡)(?:所需|需要|的)", text)
            and not re.search(r"如果|假设|若|除非|误以为|并非|错误", text)):
        if worked_contribution(points, False) is not None:
            return "threshold_confusion"
    if (_has(r"(?:未|没有)(?:说明|给出|列明)收费(?:方式|标准|规则)", source)
            and _has(r"(?:费用|收费(?:方式|标准|规则)?)[^。！？]{0,24}(?:仍按原|仍然沿用|不在此次调整范围|保持不变)", text)
            and not _has("不能|不可|不代表|不意味|无法|是否|不能据此|假设|误以为", text)
            and not _has("收费.{0,8}(?:未变|不变|仍按|照旧)", source)):
        return "unstated_fee_continuation"
    # A qualifier on a later sentence must not excuse an earlier
    # categorical claim. Keep each objection tied to its own calculation.
    for clause in re.split(r"[。！？!?\n]|\.(?!\d)", text):
        if _has(r"误以为|错误|并非|假如|如果|不代表|不能说|不一定|不是|"
                r"\b(?:not true|incorrect|whether|mistake|wrong|avoid|false|suppose)\b", clause):
            continue
        if (_has(r"(?:平均分|均值)", source)
                and _has(r"无法[^。！？]{0,16}推(?:导出|[出知断])任何关于(?:分数|成绩)分布的?(?:信息|或)", clause)):
            return "distribution_overstatement"
        if (_has(r"\b(?:respondents|survey responses)\b", source)
                and _has(r"\b(?:any|every) calculation (?:about|involving|for) (?:the )?(?:attendees|participants|members)"
                         r" (?:always )?(?:uses|must use) \d+ as (?:its|the) denominator", clause)):
            return "population_overstatement"
        if (_has("平均|均值|商", source + text) and _has(r"÷|/|除以", text)
                and _has(r"(?:商|结果)(?:精确到|一定是|必须是|必为|为)整数[,， ]*因为(?:计算中)?"
                         r"(?:所有数字|参与计算的数|被除数和除数)都?是整数", clause)
                and not _has(r"整除|余数|取整|舍入|整数除法", clause)):
            return "integer_division"
    if _missing_group_claim(text, source):
        return "missing_group_scope"
    if _forced_duration(text, source):
        return "duration_scope"
    if lesson_cost_issue(text, source):
        return "unit_scope"
    return claim_issue(text, source)


def _missing_opening(stem: str, answer: str, source: str, explanation: str = "") -> bool:
    # Closing time bounds a visit. It doesn't establish admission or opening.
    missing = (r"\b(?:no opening (?:time|hour)s?|opening (?:time|hour)s? (?:are |were |is )?(?:not (?:given|listed|specified)|unknown))\b"
               r"|(?:未|没有)(?:说明|给出|列出|提供)?(?:开放|开门|开馆)时间")
    planned = _has(r"\b(?:enter|visit|arrive)\b.{0,48}\bat \d{1,2}[:.]\d{2}", stem)
    open_at_time = _has(r"^[a-z ]{1,32}\b(?:will be|is|are) open at (?:the )?(?:planned|given|stated)\b", answer)
    direct = (_has(r"\b(?:can|may|will|is)\b.{0,45}\b(?:enter|open|admit\w*)\b|能否入内|会开门吗|能进入吗", stem)
              and _has(r"^\s*(?:yes\b|可以|能进入|会开门)", answer)
              and _has(r"clos(?:e[sd]?|ing)|关门|闭馆", answer))
    # A named location offered as available asserts both sides of the
    # opening interval. A question about the closing bound alone does not.
    availability = (
        _has(r"\b(?:which|what)\b[^?!.]{0,48}\b(?:open|available|accessible)\b|哪.{0,14}(?:开放|可进|能进|可用)", stem)
        and _has(r"\d{1,2}[:：.]\d{2}|\d+点", stem)
        and not _has(r"could|possibly|may be|not yet closed|closing constraint|might|可能|尚未闭馆", stem)
        and not _has(r"unknown|not (?:known|given|enough)|cannot|insufficient|unclear|unsure|"
                     r"impossible to (?:tell|determine)|无法|不确定|未知|不足", answer)
        and _has(r"\b(?:is|are|still|remain|remains) (?:still )?(?:available|open|accessible)\b"
                 r"|(?:仍然?|可以|能够|正常)(?:进入|开放|使用)", explanation)
        and not _has(r"\b(?:if|whether|cannot|not necessarily|may be|no guarantee)\b|不一定|无法|是否", explanation)
    )
    return (_has(missing, source)
            and _has(r"clos(?:e[sd]?|ing)|关门|闭馆", source)
            and (direct or availability or (planned and open_at_time))
            and not _has(r"\b(?:opens (?:at|from)|open from|opens? daily|opens? every|already open|assum\w*|suppose|if (?!\w+ arriv)|normally|except|entry allowed)\b"
                         r"|(?<!没)(?:已经开放|假[如设]|若|可以入内)|\d[:：]\d\d\s*(?:开门|开放)", source + "\n" + stem))


def _subset_total(stem: str, key: str, source: str, explanation: str = "") -> bool:
    """A pass count within a subset bounds the overall rate but need not fix it.

    Ignore questions about minimums, joint proportions, and new observations
    of the complement. Do not infer missingness from the absence of a quote.
    """
    unknown = (r"\bno (?:(?:test|exam|quiz) )?results? for (?:the )?non[- ]?(?:attendees|participants)\b"
               r"|\b(?:results?|scores?) for (?:the )?non[- ]?(?:attendees|participants) (?:were |are )?"
               r"(?:missing|unknown|not recorded)\b|未(?:记录|公布)未(?:参加|参训)者|未参训者(?:的)?(?:成绩|结果)(?:未知|未记录)")
    if not _has(unknown, source + "\n" + stem):
        return False
    # A change to the scenario can add or qualify the missing information.
    absent_removed = re.sub(unknown, "", stem, flags=re.I)
    if _has(r"\b(?:non[- ]?(?:attendees|participants)|everyone|nobody|no one|others|except|remaining|"
            r"minimum|at least|maximum|at most|lower bound|known to have|all attended|assuming|assume|"
            r"attended and passed|participated and passed|passed and attended|recorded as passing)\b"
            r"|未参训者|未参加者|至少|至多|全部参加|其余|下限|上限|已知通过|参加并通过|假设", absent_removed):
        return False
    population = r"(?:all|the entire) (?:\d+ )?(?:survey |surveyed )?(?:respondents|students|members|employees)"
    total = (rf"\b(?:share|percent(?:age)?|fraction|proportion) of {population} (?:who )?(?:passed|completed)\b"
             rf"|\b(?:pass|completion) rate (?:among|for|of) {population}\b"
             r"|(?:全体|所有)(?:受访者|会员|学生|员工)(?:中|的)?(?:通过|完成)")
    subset = (r"\b(?:of those who (?:attended|took part|participated)|among (?:the )?(?:attendees|participants)|"
              r"(?:attendees|participants) (?:who )?(?:passed|completed))\b|(?:在|其中)(?:参训者|参与者|参加者)中")
    if not _has(subset, stem + "\n" + source):
        return False
    # Use a stated definition, never guess whether 'participants' refers
    # to the full sample or just the observed subgroup.
    defined = re.sub(r"\ball (?:participants|people|members) \((" + population + r")\)", r"\1", stem, flags=re.I)
    if _has(total, defined) and re.fullmatch(
        r"\s*(?:\d+(?:\.\d+)?\s*(?:%|percent)|\d+\s*(?:/|out of)\s*\d+|0?\.\d+)[.。]?\s*", key, re.I
    ):
        return True
    # A yes/no answer may also assert an exact total in its explanation.
    return (_has(total, explanation)
            and _has(rf"\b(?:pass|completion) rate (?:among|for|of) {population} is \d+(?:\.\d+)?%", explanation)
            and _has(r"^\s*yes\b", key)
            and not _has(r"\b(?:if|could|possibly|unknown|assum\w*|might|cannot|example)\b", explanation))


def _dated_event(stem: str, answer: str, source: str) -> bool:
    """Do not turn a restriction on the date of a score into a filing deadline."""
    if not _has(r"\bscores? from (?:the )?.{0,22}day only\b", source):
        return False
    if (_has(r"\blog (?:also )?(?:shows|includes|contains) (?:a )?score [^.?!]{0,86}"
             r"(?:the day before|from (?:a |the )?different day)\b", stem)
            and not _has(r"\b(?:suppose|hypothetical|assum\w*|another|mistak\w*|error|invalid|contradict\w*)\b", stem)):
        return True
    if _has(r"\b(?:recorded|entered|submitted|logged|filing|deadline)\b", source):
        return False
    return (_has(r"\b(?:score|it|result) was (?:recorded|entered|logged) on (?:a |the )?.{0,22}day\b", stem)
            and _has(r"^no,? because (?:the |this )?(?:score|result) is from (?:a |the )?.{0,22}day\b", answer)
            and not _has(r"\b(?:taken|earned|scored|tested) on (?:a |the )?.{0,22}day\b", stem))


def _order_count(stem: str, answer: str, source: str) -> bool:
    """Units ordered need not be the number of orders."""
    if not re.fullmatch(r"\d{1,10}(?: orders?)?[.]?", answer, re.I):
        return False
    return (_has(r"\borders for \d+ [a-z]+s\b", stem)
            and _has(r"\b(?:number of|how many) (?:unpaid|paid) orders\b", stem)
            and not _has(r"\b(?:each order|per order|every order|one [a-z]+ per|single|individual|separate|order size|\d+ orders?)\b", stem + "\n" + source))


def _order_unit_conflict(stem: str, answer: str, source: str) -> bool:
    """An additional payment for n orders does not specify n items."""
    if not _has(r"\b(?:paid for|payment for|pay for) \d+ (?:of the )?(?:unpaid )?orders\b", stem):
        return False
    qty = re.fullmatch(r"\d{1,9} ([a-z]{2,24}s)[.]?", answer, re.I)
    if not qty or qty[1].lower() in {"credits", "dollars", "orders", "sales", "payments"}:
        return False
    batch = re.search(rf"\borders for \d+ {re.escape(qty[1])}\b", stem, re.I)
    if not batch:
        return False
    rest = stem[:batch.start()] + stem[batch.end():] + "\n" + source
    return not _has(r"\b(?:each order|per order|every order|single[- ]item|separate orders|"
                    r"orders? (?:of|containing|covering) (?:one|\d+)|orders? for one)\b", rest)


def _inverted_bound(stem: str, proof: str, source: str) -> bool:
    """Known passes are a lower bound when the other results are missing."""
    if not _has(r"\bno (?:test |exam |quiz )?results for (?:the )?non[- ]?attendees\b", source):
        return False
    if not _has(r"\b(?:maximum|minimum|upper bound|lower bound|highest|lowest)\b", stem):
        return False
    if _has(r"\b(?:not|wrong|mistake|false|cannot|incorrect|never)\b", proof):
        return False
    for extreme, event in ((r"maximum|upper bound|highest", "failed"),
                           (r"minimum|lower bound|lowest", "passed")):
        if _has(rf"\b(?:{extreme})\b[^.!?]{{0,60}}\b(?:share|rate|percentage|fraction)\b"
                rf"[^.!?]{{0,65}}\b(?:passing|passed|pass)\b[^.!?]{{0,36}}"
                rf"(?:if|when) all (?:the )?non[- ]?attendees {event}\b", proof):
            return True
    return False


def _narrow_count_asides(q: dict, answer: str, source: str) -> dict:
    """Keep an independently supported computation; never infer units or outcomes."""
    stem = q["stem"]
    proof = q.get("explanation", "")
    prefix, dot, tail = proof.rstrip(". ").rpartition(". ")
    if not dot or _has(r"\b(?:why|mistake|wrong|false|explain|except)\b", stem):
        return q
    # A money total stands alone. An appended count in orders is extraneous
    # when all the inputs count physical items and no order size was given.
    if (re.fullmatch(r"(?:the )?\d{1,9} unpaid orders (?:are (?:excluded|not included)|"
                     r"do not generate revenue|contribute no revenue|are not sales)", tail, re.I)
            and re.fullmatch(r"\d{1,10}(?:\.\d{1,4})? (?:credits|dollars|euros)", answer, re.I)
            and _has(r"\borders for \d+ [a-z]+s\b", stem)
            and _has(r"\b(?:receipts|revenue)\b", stem)
            and _has(r"\bpaid items only\b|\bonly paid items\b", source)
            and _has(r"(?<![\d.])" + re.escape(answer) + r"$", prefix)
            and _has(r"[×*]|\btimes\b", prefix)):
        return {**q, "explanation": prefix + "."}
    # Conditional questions don't need speculation about a different group.
    if (_has(r"\bconditional share of (?:training )?attendees who passed\b", stem)
            and not _has(r"\b(?:overall|non[- ]?attendees|all respondents|both rates)\b", stem)
            and _has(r"^(?:suppose|if|imagine)\b", stem)
            and _has(r"\battendees\b", prefix) and _has(r"\bpassed\b", prefix)
            and re.fullmatch(r"\d+(?:\.\d+)?%", answer) and prefix.endswith("= " + answer)
            and _has(r"\b(?:overall|all respondents)\b", tail)
            and _has(r"\b(?:unknown|cannot be (?:calculated|determined))\b", tail)
            and _has(r"\bnon[- ]?attendees\b", tail)
            and _has(r"\b(?:no (?:test |exam )?results|missing (?:results|outcomes))\b", tail)
            and not _has(r"\b(?:but|except|however|unless|actually|instead)\b|[\d;:]", tail)):
        return {**q, "explanation": prefix + "."}
    return q


def _survey_population(q: dict, answer: str, source: str) -> dict:
    """Specify the intended survey group only when the proof already names it."""
    stem = q["stem"]
    if not (_has(r"^(?:unknown|cannot be determined)\b", answer)
            and _has(r"\b\d+ responses\b", stem) and _has(r"\b\d+ attendees\b", stem)
            and _has(r"\bno (?:test |exam )?results for non[- ]?attendees\b", stem)
            and _has(r"\bsurvey responses\b", source)
            and _has(r"\b(?:total respondents|entire group)\b", q.get("explanation", ""))):
        return q
    new = re.sub(r"\ball participants(?= who passed\b)", "all survey respondents", stem, count=1, flags=re.I)
    return {**q, "stem": new} if new != stem and len(new) <= 500 else q


def _unordered(stem: str, source: str, options: list[dict]) -> bool:
    if not (_has(r"\bfirst step\b|第一步", stem) and _has(r"\b(?:stock|inventory)\b|库存", stem + "\n" + source)):
        return False
    if _has(r"\b(?:first|before subtracting|must (?:start|begin)|in order|step 1|sequence|procedure)\b|第一步|首先|先扣|按顺序", source):
        return False
    if _has(r"\b(?:if|assume|after|must start|given the order)\b|假设|若|已知顺序", stem):
        return False
    choices = "\n".join(o["text"] for o in options)
    return (_has(r"\bsubtract (?:the )?reserved|扣(?:除|减)预留", choices)
            and _has(r"\b(?:subtract (?:the )?dispatched|start with (?:the )?opening)|扣(?:除|减)发货|期初", choices)
            and _has(r"\breserv\w*|预留", source) and _has(r"\bdispatch\w*|发货", source))


def _standalone_proof(q: dict, source: str) -> dict:
    """Keep a complete proof when a detached aside adds an invalid inference."""
    text = q.get("explanation", "")
    stem = q["stem"]
    prefix, dot, tail = text.rstrip(". ").rpartition(". ")
    if not dot or not prefix or _has(r"\b(?:why|incorrect|false|wrong|except|not)\b", stem):
        return q
    if (_has(r"\b(?:FIFO|arrival order)\b", stem) and _has(r"\bfirst\b", stem)
            and _has(r"\bin arrival order\b", source)
            and _has(r"\b(?:oldest|earliest|arrived first)\b.*\bfirst\b", prefix)
            and re.fullmatch(r"no durations? (?:are|were) recorded(?: \(p\d+\))?, "
                             r"so duration (?:is irrelevant|does not affect (?:the )?order)", tail, re.I)):
        return {**q, "explanation": prefix + "."}
    if (_has(r"\bdifference\b", stem) and _has(r"\bconditional share\b", stem)
            and _has(r"\bsubgroup size as (?:the )?denominator\b", prefix)
            and _has(r"\b(?:entire|whole) group size as (?:the )?denominator\b", prefix)
            and _has(r"\bexample\b", tail) and _unknown_rate(tail, source)):
        return {**q, "explanation": prefix + "."}
    return q


def _unknown_rate(text: str, source: str) -> bool:
    """No missing outcome may be silently counted as a known failure."""
    if not _has(r"\bno (?:(?:test|quiz|exam) )?results for (?:the )?non[- ]?(?:attendees|participants)\b", source):
        return False
    return (_has(r"\b(?:share|percentage|fraction|proportion) of all (?:survey )?(?:respondents|students|employees)"
                 r" who passed (?:is|equals) \d+(?:\.\d+)?(?:%|/\d+| out of \d+)", text)
            and not _has(r"\b(?:if|assum\w*|could|unknown|wrong|at least|minimum|not|would)\b", text))


def narrow_denial(q: dict, points: list[dict]) -> dict:
    """Preserve a decisive disqualification, drop a separate blanket inference.

    Silence on fees doesn't erase a failed prerequisite. It cannot authorize
    an affirmative eligibility claim either. Never edit an option or the key.
    """
    answer = next(o["text"] for o in q["options"] if o["id"] == q["correct_id"])
    source = "\n".join(p["quote"] for p in points)
    q = _standalone_proof(q, source)
    q = _narrow_count_asides(q, answer, source)
    q = _survey_population(q, answer, source)
    if not re.match(r"^(?:不能|不可以|不符合)", answer) or _has("收费|费用", q["stem"] + answer):
        return q
    text = q["explanation"]
    tail = re.search(r"(?<=。)(?:收费方式|费用|收费标准)不影响(?:申请资格|能否预约|预约资格)。?$", text)
    if not tail or not re.search(r"(?:不足|未达|少于|低于).{1,28}(?:不能申请|不符合|不能预约)。$", text[:tail.start()]):
        return q
    if claim_issue(tail[0], "\n".join(p["quote"] for p in points)) != "unstated_eligibility_rule":
        return q
    return {**q, "explanation": text[:tail.start()]}


def question_issue(q: dict, points: list[dict]) -> str:
    source = "\n".join(p["quote"] for p in points)
    stem = q["stem"]
    answer = next(o["text"] for o in q["options"] if o["id"] == q["correct_id"])
    if issue := record_question_issue(stem, answer, q.get("explanation", ""), source):
        return issue
    if cost_issue(q, source):
        return "unit_scope"
    if _missing_opening(stem, answer, source, q.get("explanation", "")):
        return "opening_unknown"
    if (_subset_total(stem, answer, source, q.get("explanation", ""))
            or (_unknown_rate(q.get("explanation", ""), source)
                and not _has(r"\b(?:if|suppose|assum\w*|also passed|no others|another)\b", stem))):
        return "unknown_complement"
    if _dated_event(stem, answer, source):
        return "entry_date"
    if _inverted_bound(stem, q.get("explanation", ""), source):
        return "population_bound"
    if _order_count(stem, answer, source) or _order_unit_conflict(stem, answer, source):
        return "items_vs_orders"
    if _unordered(stem, source, q["options"]):
        return "unordered_steps"
    return claim_issue(q.get("explanation", "") + "\n" + q.get("hint", ""), source, stem=stem)
