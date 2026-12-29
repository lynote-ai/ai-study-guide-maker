"""Prepare a self-contained worked solution for both independent reviews."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

_LABEL = re.compile(r"(?:\b(?:option|choice)\s+|选项\s*)([a-d])(?![a-z0-9])", re.I)
_SENTENCE = re.compile(r"(?<=[。!?！？])\s*|(?<=\.)\s+(?=[A-Z])")
_DERIVATION = re.compile(
    r"=|÷|×|≈|\b(?:subtract|divide|add|multiply|so|therefore|hence|because|means|since|minus|leaves)\b"
    r"|由于|所以|因此|根据|得到|故|除以|加上|减去|乘以|于是|可得", re.I,
)
_CAUTION = re.compile(
    r"\b(?:instead|except|otherwise|provided|unless|however|correction|only if|actually|revised|"
    r"must also|yet|not necessarily|at least one|in fact)\b|除非|但是|其实|例外|更正|补充|"
    r"注意|改为|修订|只有|还需|未必|仍须|前提|才可|才行|否则|纠正", re.I,
)
_DISTRACTOR = re.compile(
    r"\b(?:incorrect|misread|wrong|mistake|ignores?|forget\w*|assumes?|mistaken\w*|"
    r"mistakes?|fails?|omits?|overlooks?|confuses?|erroneous\w*|incorrectly|would result|"
    r"might|probably|possibly|suggests?|uses?|used)\b|误|错|不对|忽略|遗漏|漏掉|混淆|可能|忘|漏算", re.I,
)
_TAG = re.compile(r"[（(]\s*(?:(?:point|fact)\s+|事实)?(p[1-9]\d{0,3}(?:\s*[,，、]\s*p[1-9]\d{0,3}){0,7})\s*[)）]", re.I)


def _has_result(prefix: str, answer: str) -> bool:
    # Require the displayed answer, including its units. A number inside
    # a larger value, time, ratio or decimal is not a stated result.
    normalize = lambda s: " ".join(unicodedata.normalize("NFKC", s).casefold().split()).rstrip(".。")
    value = normalize(answer)
    # In a two-result comparison require both explicitly derived results
    # in their respective units. Never match a percentage as a point change.
    pair = re.fullmatch(
        r"(?:the )?(?:increase|change) is (\d+(?:\.\d+)? percentage points?)"
        r" and (?:the )?relative (?:increase|change) is (\d+(?:\.\d+)?%)", value
    )
    if pair:
        return all(_has_result(prefix, part) for part in pair.groups())
    if not re.fullmatch(r"\d+(?:\.\d+)?(?:\s*[%\u4e00-\u9fffa-z]+)?(?: [a-z]+)?", value):
        return False
    text = normalize(prefix)
    for match in re.finditer(r"(?<![a-z0-9.,:/+\-−])" + re.escape(value) + r"(?![a-z0-9%:/]|\.\d)", text):
        before = text[:match.start()].rstrip()
        if re.search(r"(?:not|isn't|不是|并非|不能|排除|而非|选项|[-−+×÷*/])$", before):
            continue
        if _DERIVATION.search(before):
            return True
    return False


def focused_solution(q: dict) -> str:
    """Remove a detachable, speculative multiple-choice appendix only.

    Never repair a key, rewrite assertions, concatenate disjoint pieces, or use
    a shorter solution to rescue an already rejected answer. Both model-based
    reviews still run on the final candidate before the learner can see it.
    """
    text = q["explanation"]
    answer = next(o["text"] for o in q["options"] if o["id"] == q["correct_id"])
    wrong = {o["id"].casefold() for o in q["options"] if o["id"] != q["correct_id"]}
    if q["correct_id"].casefold() in wrong or re.search(
        r"why|explain|mistake|which .*false|incorrect|choose all|为什么|解释|错误|不正确|误区", q["stem"], re.I
    ):
        return text
    lines = _SENTENCE.split(text)
    first = next((i for i, line in enumerate(lines) if _LABEL.match(line.lstrip())), None)
    if not first:
        return text
    tail = lines[first:]
    if not all(_LABEL.match(s.lstrip()) for s in tail if s.strip()):
        return text
    suffix = "".join(tail)
    names = {k.casefold() for k in _LABEL.findall(suffix)}
    # Detachable claims about distractors can also mislabel rates as
    # absolute changes or attribute a hypothetical denominator to the learner.
    cautions = re.sub(r"\bdivided by [a-z ]{1,30} instead of [a-z ]{1,30}[.]?$", "", suffix, flags=re.I)
    speculative = (_DISTRACTOR.search(suffix)
                   or re.search(r"\b(?:would be|is the relative (?:increase|change), not)\b", suffix, re.I))
    if not names <= wrong or not speculative or _CAUTION.search(cautions):
        return text
    # Bound the cut by the actual first label, preserving punctuation and
    # any decimal formatting in the worked solution.
    prefix = text[:text.index(tail[0])].rstrip()
    if (len(prefix) < 20 or _LABEL.search(prefix) or not _has_result(prefix, answer)
            or re.search(r"(?i)\b(?:not|never|wrong|incorrect)\b|错误|并非|不成立", prefix)):
        return text
    return prefix


def cite_explicit_refs(q: dict, points: list[dict]) -> dict:
    """Resolve explicit author references against real chapter IDs only."""
    by_id = {p["pid"]: p for p in points if "pid" in p}
    if len(by_id) != len(points):
        return q
    refs = list(q["evidence"])
    for match in _TAG.finditer(q["explanation"]):
        ids = re.split(r"\s*[,，、]\s*", match[1])
        if not all(pid in by_id for pid in ids) or any(match[0] in p["quote"] for p in points):
            continue
        for pid in ids:
            ref = {k: by_id[pid][k] for k in ("quote", "locator", "source_name")}
            if ref not in refs:
                refs.append(ref)
    return {**q, "evidence": refs}


def _direction_hint(stem: str, hint: str) -> str:
    """Replace a reversed division only for the fixed-cost coverage question."""
    if (re.search(r"收支相抵|收支平衡|盈亏平衡|保本", stem)
            and re.search(r"多少|几笔|几单|数量|订单量", stem)
            and re.search(r"净(?:贡献|收益|收入|利润)|单笔贡献|每笔贡献|单位贡献|边际贡献", hint)
            and re.search(r"(?:再|然后|接着|贡献|收益|收入|利润)\s*(?:除以|÷|/)\s*固定(?:费用|成本|支出)", hint)
            and not re.search(r"不应|不可|不能|别|不要|错误|避免|不是", hint)):
        return "先算出每个单位的净贡献。要覆盖固定费用，需要多少个单位的净贡献？"
    if (re.search(r"\bbreak[ -]even\b", stem, re.I)
            and re.search(r"\b(?:how many|number of)\b", stem, re.I)
            and re.search(r"\b(?:contribution|margin)\b", hint, re.I)
            and re.search(r"\bdivid(?:e|ing)\b[^.;!?]{0,42}\bby (?:the )?fixed (?:fees?|costs?)\b", hint, re.I)
            and not re.search(r"\b(?:not|never|avoid|mistake|wrong|incorrect)\b", hint, re.I)):
        return "Find the net contribution per unit. How many such contributions would cover the fixed cost?"
    return ""


def _recall_hint(stem: str, hint: str) -> str:
    """Ask for the decision procedure instead of supplying the conclusion."""
    if (re.search(r"\b(?:who|which|what)\b.{0,50}\bfirst\b", stem, re.I)
            and re.search(r"\bfirst[- ]in(?:[, -]+first[- ]out\b|['’\"] part\b)", hint, re.I)):
        return "Sketch a queue with two arrivals at different times. Apply the ordering rule to the next departure."
    if re.search(r"(?:哪|谁).{0,6}(?:条|记录|任务|作业)", stem) and "先进先出" in hint:
        return "按到达顺序列出已有内容，查找原文中的处理规则，再考虑下一步会怎样。"
    if (re.search(r"\b(?:gap|difference)\b", stem, re.I)
            and re.search(r"\b(?:positive|negative|zero)\b", stem, re.I)
            and re.search(r"\b(?:positive|negative|zero)\b\s*(?:=|means|indicates)", hint, re.I)):
        return "Check the subtraction order in the definition. What does this sign tell you about the two quantities?"
    # Reveal the method but not the supplied definition or quoted answer.
    if re.search(r"\b(?:what does|what is|does the|which)\b|表示什么|含义|意味着什么", stem, re.I):
        prefix, sep, tail = hint.partition("：" if "：" in hint else ":")
        if (sep and len(prefix) >= 6 and tail.strip()
                and re.match(r"^(?:recall|read|look for|think about)\b|^回[想忆]", prefix, re.I)
                and not re.search(r"\d$|[?？]", prefix)
                and not re.search(r"\b(?:if|whether|how|consider)\b|如何|是否|[?？]", tail, re.I)):
            if re.fullmatch(r"(?:Read|Look) carefully|Recall the (?:formula|rule)|Read (?:point )?p\d+ carefully", prefix, re.I):
                return "Identify the quantity or condition in the question. Which part of the rule applies to it?"
            return prefix.rstrip() + ("。" if re.search(r"[\u4e00-\u9fff]", prefix) else ".")
    return ""


def method_hint(q: dict) -> str:
    """Replace an overt, terminal numerical answer with a question about the method.

    The replacement introduces no quantities or new evidence. Skip hypothetical
    values and labels for a different quantity. An independent reviewer sees
    the final version along with the actual exercise.
    """
    hint, stem = q["hint"], q["stem"]
    direction = _direction_hint(stem, hint)
    if direction:
        return direction
    if (re.search("下标|索引", stem) and "长度" in stem
            and re.search(r"(?:(?:结束|停止)(?:下标|索引).{0,18}(?:加上?1|[+] *1)|长度等于停止下标)", hint)
            and not re.search("最后|末个|最后一次|不加|无需|不要|不能|减去?1", hint)
            and re.search("不(?:再?读取|包含|含)", stem + hint)):
        return "先标出第一个实际访问的位置和第一个不再读取的位置，再数两者之间访问了几个元素。"
    recall = _recall_hint(stem, hint)
    if recall:
        return recall
    if "平均分" in stem and re.search("合并|总体", stem):
        groups = set(re.findall("[甲乙丙丁戊己庚辛壬癸]班", stem))
        if len(groups) >= 2 and set(re.findall("[甲乙丙丁戊己庚辛壬癸]班", hint)) - groups:
            return "分别用每班人数和平均分求出总分。合并后，应该用哪个人数作分母？"
    if (re.search(r"\b(?:queue|jobs?)\b", stem, re.I)
            and re.search(r"\bcompletes?\b.{0,48}\bin arrival order\b", stem, re.I)
            and re.search(r"\bbefore (?:any )?new jobs are (?:started|touched)\b", hint, re.I)):
        return "Track completions in arrival order. Compare the completed count with the original queue size."
    value = next(o["text"] for o in q["options"] if o["id"] == q["correct_id"])
    value = unicodedata.normalize("NFKC", value).strip().rstrip(".。")
    if "缓存" in stem and "最早" in stem:
        identifier = re.fullmatch(r"(?:记录|编号)?(\d{1,9}|[A-Za-z])", value)
        cue = unicodedata.normalize("NFKC", hint).strip().rstrip(".。!")
        if (identifier and not re.search(r"是否|不一定|不可能|并非|不等于|错误|反例", cue)
                and re.search(rf"(?:最早(?:留下|写入|剩余)?(?:的)?(?:是|为)(?:记录|编号)?|"
                              rf"(?<=\d)\s*(?:=|等于)\s*){re.escape(identifier[1])}$", cue)):
            return "先记录已有内容和写入顺序。每次空间用完后，根据淘汰规则更新队列，再看最早留下的记录。"
    if not re.fullmatch(r"\d{1,9}", value):
        return hint
    text = unicodedata.normalize("NFKC", hint).strip().casefold().rstrip(".。!")
    if re.search(r"\bif\b|unless|whether|hypothetical|若|如果|假设|是否|不一定|错误|假如", text):
        return hint
    if re.search(r"下标|索引", stem) and "长度" in stem and re.search(
        rf"长度(?:就|应)?(?:是|为|等于|=)\s*{value}$", text
    ):
        return "先标出起始下标和停止位置，再判断停止位置是否计入长度。"
    if "缓存" in stem and "最早" in stem and re.search(
        rf"最早(?:记录|的记录|编号)?(?:是|为|等于|=)\s*{value}$", text
    ):
        return "按写入顺序追踪每次满载后的变化，再看最早留下的是哪条记录。"
    if re.search(r"\b(?:index|indices|array|slice)\b", stem, re.I) and "length" in stem.lower() and re.search(
        rf"\blength (?:is|equals|=) {value}$", text
    ):
        return "Mark the start and stop indices. Does the stopping position count toward the length?"
    if "cache" in stem.lower() and "oldest" in stem.lower() and re.search(
        rf"\boldest(?: record| entry)? (?:is|=) (?:record )?{value}$", text
    ):
        return "Trace what happens when the cache fills, then identify the oldest entry still present."
    return hint


_FINAL_AMOUNT = re.compile(
    r"^(?:(?:so|thus|hence|therefore|finally|in total),?\s+)?(?:the\s+)?(?:final\s+|total\s+)?"
    r"(result|answer|charge|fee|cost|price|payment|balance|amount due)"
    r"\s*(?:is|equals|comes to|=|:)\s*"
    r"|^(?:所以|因此|故|最终|合计)?[, ]*(?:最终|总)?(结果|答案|应付金额|应付|收费|费用|价格|余额)"
    r"\s*(?:为|是|共|等于|=|:)?\s*", re.I
)
_MONEY = re.compile(r"\b(?:fee|cost|price|charges?|charged|pay|payment|paid|owe|owing)\b|应付|收[取费]|费用|价格|多少钱", re.I)
_NUMBER_UNIT = re.compile(r"([+-]?[0-9]{1,12}(?:\.[0-9]{1,8})?)\s*(%|[a-z]{2,16}|[\u4e00-\u9fff]{1,4})?", re.I)


def _quantity_conflict(stem: str, line: str, answer: str) -> bool:
    """Only compare the same explicitly named target with the same unit.

    A different amount in the work may be a rate, subtotal, example or
    hypothetical. Do not mine intermediate numerals for substitute answers.
    """
    match = _FINAL_AMOUNT.match(line)
    if not match:
        return False
    target = (match[1] or match[2]).casefold()
    if target in {"balance", "余额"}:
        if not re.search(r"\bbalance\b|余额", stem, re.I):
            return False
    elif target not in {"answer", "result", "答案", "结果"} and not _MONEY.search(stem):
        return False
    given = _NUMBER_UNIT.fullmatch(line[match.end():])
    key = _NUMBER_UNIT.fullmatch(answer.rstrip(".。"))
    if not given or not key or (given[2] or "").casefold() != (key[2] or "").casefold():
        return False
    return Decimal(given[1]) != Decimal(key[1])


_LENGTH_CALC = re.compile(
    r"(?:(?:因此|所以|故),?\s*|(?:therefore|so),?\s*)?(?:the )?"
    r"(?:(?:片段|数组|区间|序列)?长度(?:为|是|等于|=)|(?:slice |array |sequence )?length (?:is|equals|=))"
    r"\s*(\d{1,9})\s*[-−]\s*(\d{1,9})(?:\s*\+\s*(1))?\s*=\s*(\d{1,9})", re.I
)


def _length_mismatch(stem: str, line: str, answer: str) -> bool:
    """A final length equation must agree with itself and the selected count.

    Don't compare a subtotal, distance or different unit with a bare option.
    Let the semantic review handle transformations and compound questions.
    """
    if not (re.search(r"长度|\blength\b", stem, re.I) and re.fullmatch(r"[0-9]{1,9}", answer)):
        return False
    match = _LENGTH_CALC.fullmatch(line)
    if not match:
        return False
    end, start, inclusive, result = match.groups()
    count = int(end) - int(start) + int(inclusive or 0)
    return count != int(result) or int(result) != int(answer)


def inconsistent_conclusion(q: dict) -> bool:
    """Check an explicit closing result against displayed alternatives, not their IDs."""
    options = {o["id"]: unicodedata.normalize("NFKC", o["text"]).strip() for o in q["options"]}
    if re.search(r"不正确|错误|不成立|哪项不|\b(?:not|wrong|incorrect|false|except)\b", q["stem"], re.I):
        return False
    text = unicodedata.normalize("NFKC", q["explanation"]).strip().rstrip(".。")
    line = re.split(r"[。!?]|\.(?!\d)\s+", text)[-1].strip()
    if re.search(r"选项|如果|假设|可能|并非|不对|误|不是|(?:\b(?:option|would|could|wrong|not|if|unless)\b)", line, re.I):
        return False
    if _length_mismatch(q["stem"], line, options[q["correct_id"]]):
        return True
    if _quantity_conflict(q["stem"], line, options[q["correct_id"]]):
        return True
    if not all(re.fullmatch(r"(?:[A-Z]|[0-9]{1,9})", v) for v in options.values()):
        return False
    found = re.search(
        r"(?:因此|所以|最终|故|[Tt]herefore,? |[Hh]ence,? |[Tt]hus,? )[^。;!?]{0,48}?"
        r"(?:内容|结果|答案|终值|数值|输出|编号|\b(?:result|output|value|answer))"
        r"(?:是|为|等于| is| equals)\s*([A-Z]|\d{1,9})$", line
    )
    return bool(found and found[1] in options.values() and options.get(q["correct_id"]) != found[1])
