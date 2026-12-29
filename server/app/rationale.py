"""Narrow, deterministic checks on a quiz explanation, before semantic review.

Never execute the supplied text. A clean result says nothing about the choice
of operands, evidence coverage or whether the problem has a unique solution.
"""

from __future__ import annotations

import re
import unicodedata

from .contribution import _terms, reversed_contribution
from .derivations import _evaluate


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold().translate(str.maketrans("−×÷", "-*/"))


# Do not grade an equation that the author is rejecting, quoting or rounding.
# Explicit "if" examples and descriptions of a learner's mistake need context.
_NON_ASSERTION = re.compile(
    r"\b(?:not|never|false|invalid|error|mistake|suppose|assume|unless|"
    r"if|would|could|might|avoid|reject|instead|assuming|claim(?:s|ed)?|wrote|thought|round\w*|about|approx\w*)\b"
    r"|不能说|不对|误算|误以为|不应|不是|不能|并非|不可|不要|不成立|不正确|举例|反例|假如|假设|如果|若|近似|约|取整|舍入"
    r"|['\"“”‘’「」『』≈≠~?]"
)
_REJECTED = re.compile(r"\b(?:wrong|incorrect|incorrectly|mistakenly|reject\w*)\b|错|舍弃|否定")
_RUN = re.compile(r"(?:[0-9()=%+*/ \t-]|\.(?=[0-9]))+")
_SEPARATORS = re.compile(r"[。;\n]|!(?!=)|\.(?!\d)")


def _false_equality(sentence: str) -> bool:
    """Only complete exact numerical expressions with an explicit operation."""
    text = re.sub(r"(?<=\d)\s*(?:percentage[ -]points?\b|percent\b|个百分点)", "%", sentence)
    for match in _RUN.finditer(text):
        raw = match[0].strip()
        if "=" not in raw or "==" in raw or not re.search(r"\d%?\s*[-+*/]", raw):
            continue
        # Do not extract fragments from a time, exponent, grouped number or
        # operation interrupted by units. Leave those for the semantic pass.
        left, right = text[:match.start()], text[match.end():]
        if raw[0] in "+-" and left and left[-1].isalpha():
            continue
        if re.search(r"\b(?:x|times|plus|minus|over|divided by)$", left):
            continue
        if re.search(r"(?:\d[:,]|[!<>^_]|[a-z])$", left) and match[0][0].isdigit():
            continue
        if re.match(r"(?:e[+-]?\d|[!^_]|[:,]\d)", right):
            continue
        raw = raw.removeprefix("=").strip()
        if "=" not in raw or any(not re.search(r"\d", part) for part in raw.split("=")):
            continue
        if raw.startswith("(") and raw.endswith(")") and raw.count("(") == 1:
            raw = raw[1:-1]
        # "3/4 * 100 = 75%" uses a common percentage display convention.
        if "%" in raw and re.search(r"(\*\s*100\b|\b100\s*\*)", raw):
            continue
        try:
            values = [_evaluate(part.strip()) for part in raw.split("=")]
        except ZeroDivisionError:
            return True
        except ValueError:
            continue
        # Repeating decimals often use "=" where "approximately" is intended.
        for value in values:
            denominator = value.denominator
            for divisor in (2, 5):
                while denominator % divisor == 0:
                    denominator //= divisor
            if denominator != 1:
                break
        else:
            if len(set(values)) > 1:
                return True
    return False


_LETTER = re.compile(
    r"(?:\b(?:the )?correct (?:answer|choice|option) is\s+(?:(?:option|choice)\s+)?"
    r"|正确(?:答案|选项)(?:为|是|:)\s*(?:选项)?)"
    r"\s*([a-d])(?=$|[,.:)]|\s+(?:because|since)\b|因为)"
)
_NAMED = re.compile(
    r"(?:\b(?:option|choice)\s+|选项\s*)([a-d])\s*"
    r"(is (?:also |the )?(?:correct|incorrect|wrong)|(?:是|才是|也是?|同样)?(?:正确|错误)(?:的)?)"
    r"(?=$|[,.:)]|\s+(?:because|since)\b|因为)"
)
_QUANTITY = re.compile(r"(-?\d{1,14}(?:\.\d{1,8})?)\s*(%|[a-z]{2,16}|[\u4e00-\u9fff]{1,3})?")
_TAGGED = re.compile(r"(?:\b(?:option|choice)\s+|选项\s*)([a-d])\s*\(([^()\n]{1,36})\)")
_NEGATIVE_QUESTION = re.compile(
    r"\b(?:except|not|false|wrong|incorrect|invalid|least|best|most)\b|错误|不正确|不成立|不符|不对|有误|最合适|最佳"
)


def _choice_conflict(sentence: str, key: str, stem: str, options: dict[str, str]) -> bool:
    for label, value in _TAGGED.findall(sentence):
        actual = _QUANTITY.fullmatch(options.get(label, ""))
        named = _QUANTITY.fullmatch(value.strip())
        if (actual and named and actual[2] == named[2]
                and _evaluate(actual[1]) != _evaluate(named[1])):
            return True
    if _REJECTED.search(sentence) and not _NAMED.search(sentence):
        return False
    if any(m[1] != key for m in _LETTER.finditer(sentence)):
        return True
    if _NEGATIVE_QUESTION.search(stem):
        return False
    for match in _NAMED.finditer(sentence):
        wrong = re.search("incorrect|wrong|错误", match[2])
        if (wrong and match[1] == key) or (not wrong and match[1] != key):
            return True
    return False


# Explicit distractor attributions: "Choosing 6 jobs incorrectly subtracts
# 15 from 9." Check the order of subtraction against that *specific* choice.
_SUBTRACT = re.compile(
    r"(?<![\w.-])(?P<amount>\d{1,12}(?: [a-z]{2,16})?) "
    r"(?:(?:incorrectly )?subtracts|(?:results|comes) from subtracting) "
    r"(?P<sub>\d{1,12}) from (?P<base>\d{1,12})"
    r"(?=$| without (?:considering|accounting for) [a-z ]+$)"
)


_TIME_RATE = re.compile(
    r"(?:each|per) (?:subsequent |additional )?(?:half[- ]?hour|hour|minute|[0-9]+ minutes?)\b"
    r"|(?:每|每满)(?:半小时|小时|分钟|[0-9]+分钟)"
)
_LIMIT = re.compile(r"\b(?:clos(?:es|ing)|end by|must finish by|no later than)\b|最迟|最晚|闭馆|关门")
_START = re.compile(
    r"(?:\b(?:start|begin)(?:s|ning|ing)? at|(?:开始|借出|借用|租用|入场)(?:时间)?(?:是|为)?)\s*\d{1,2}:\d\d"
    r"|\d{1,2}:\d\d\s*(?:开始|借出|借用|租用|入场)"
)
_ACTUAL = re.compile(
    r"(?:\b(?:ends?|ending|returns?|returned|until|through|to|finish(?:es)?)\s+(?:at\s+)?"
    r"(?:\d{1,2}:\d\d|closing|close)\b|\b(?:duration|stays?|lasts?|lasting|uses?|full|longest|"
    r"maximum|minimum|latest|earliest|fixed|flat|possible|range|up to|could|might)\b"
    r"|\b(?:for|after)\s+(?:\d+|one|two|three|half|an?)\b|(?:\d+|one|two|three|a half|an)[ -](?:hour|minute)"
    r"s?\b|到\d|至\d|归还时间|使用了|时长|借了|借满|用满|持续|最多|最少|按上限|最高|最低|固定|一口价|"
    r"(?:\d+|一|二|两|半)(?:小时|分钟)|\d{1,2}:\d\d\s*(?:结束|归还|离场))"
)


def _missing_duration(stem: str, answer: str, evidence: list[dict]) -> bool:
    """Catch a narrow case where a deadline is treated as actual time used.

    Leave fixed charges, upper bounds, unknown answers and stated lengths to
    the semantic reviewer. No duration or amount is inferred here.
    """
    if not _START.search(stem) or not re.search(r"\b(?:fee|cost|charges?|charged|pay|price)\b|费用|收费|应付|多少钱", stem):
        return False
    if _ACTUAL.search(stem) or not re.fullmatch(
        r"[$¥€]?\s*[1-9]\d{0,8}(?:\.\d+)?\s*(?:credits?|dollars?|yuan|euros?|元|积分)?[.。]?", answer
    ):
        return False
    source = _fold(" ".join(p["quote"] for p in evidence))
    if re.search(r"fixed|flat fee|minimum charge|lasts exactly|ends at|every session lasts|固定|起步价|均为|实际归还", source):
        return False
    return bool(_TIME_RATE.search(source) and _LIMIT.search(source)
                and re.search(r"\bfree\b|免费", source))


def _rounding_claim(q: dict, stem: str, answer: str) -> bool:
    """A silent tariff does not imply that a fraction of a billing unit is free."""
    if not re.fullmatch(r"[$¥€]?\s*\d{1,9}(?:\.\d{1,8})?\s*(?:credits?|dollars?|yuan|euros?|元|积分)?[.。]?", answer):
        return False
    source = _fold(" ".join(p["quote"] for p in q.get("evidence", [])))
    if not _TIME_RATE.search(source) or not re.search(
            r"\bno rounding rule\b|(?:未|没有)(?:给出|明确|规定|说明)?(?:零头|取整)", source):
        return False
    if re.search(r"\b(?:round\w*|only full|ignore|assum\w*|suppose|partial|complete|minimum)\b|取整|不足|忽略|假设|至少", stem):
        return False
    text = _fold(q["explanation"])
    return bool(re.search(
        r"\bno rounding rule\b.{0,35}\bso (?:only (?:full|complete)|no full|no charge)"
        r"|(?:没有|未给出)(?:取整|零头).{0,12}(?:所以|因此|故)(?:只计|不计|不收)", text))


_TARGET = re.compile(r"要收支(?:相抵|平衡),至少需要完成多少笔订单\?$")


def clarify_threshold(q: dict) -> dict:
    """Disambiguate the minimum only after replaying a closed proof from citations.

    No option, key, explanation, or evidence is changed. Anything outside this
    grammar still goes through the standard equality and semantic checks.
    """
    stem = _fold(q["stem"])
    if not _TARGET.search(stem) or q.get("kind") != "application":
        return q
    terms = _terms(q.get("evidence"), citations=True)
    if not terms:
        return q
    _, cost, fixed, unit = terms
    amount = rf"([1-9][0-9]{{0,5}})个?{unit}"
    prefix = _TARGET.sub("", stem)
    reset = re.fullmatch(
        rf"(?:假设|若)每笔已?完成订单的收入(?:改|变)为{amount},消耗(?:改|变)为{amount},"
        rf"固定费用仍为{fixed}个?{unit},且没有取消订单。", prefix)
    keep = re.fullmatch(
        rf"(?:假设|若)当天固定费用为{fixed}个?{unit},但每笔已?完成订单的收入(?:改|变)为{amount},消耗不变。", prefix)
    if reset:
        price, cost = map(int, reset.groups())
    elif keep:
        price = int(keep[1])
    else:
        return q
    net = price - cost
    if net <= 0 or fixed % net == 0:
        return q
    floor = fixed // net
    count = floor + 1
    choices = {o["id"]: o["text"].strip() for o in q["options"]}
    if (choices.get(q["correct_id"]) != f"{count}笔" or len(set(choices.values())) != len(q["options"])
            or not all(re.fullmatch(r"[1-9][0-9]{0,5}笔", v) for v in choices.values())):
        return q
    # Accept a fractional intersection followed by an explicit coverage
    # conclusion, never a claim that rounding restores exact equality.
    proof = _fold(q["explanation"])
    start = rf"每笔已?完成订单的净贡献是{price}减{cost}等于{net}个?{unit}。固定费用[是为]{fixed}个?{unit}。"
    coverage = rf"至少需要{count}笔(?:订单)?才能(?:覆盖|超过)固定费用"
    direct = (start + rf"收支相抵所需订单量是{fixed}除以{net}等于([0-9]+\.[0-9]{{1,6}}),"
              rf"但订单量必须是整数,所以{coverage}。")
    equation = (start + rf"设x为订单数,则{net}x等于{fixed},解得x等于{fixed}除以{net},约等于([0-9]+\.[0-9]{{1,6}})。"
                rf"由于订单数必须是整数,{coverage},因为{floor}笔的净贡献是{floor * net}个?{unit},"
                rf"不足以支付{fixed}个?{unit}。")
    exact = re.fullmatch(direct, proof)
    match = exact or re.fullmatch(equation, proof)
    if not match:
        return q
    scale = 10 ** len(match[1].split(".")[1])
    error = abs(int(match[1].replace(".", "")) * net - fixed * scale)
    if (exact and error) or error * 2 >= net:
        return q
    return {**q, "stem": q["stem"][:len(prefix)] + "至少需要完成多少笔订单才能覆盖固定费用而不亏损？"}


def _rounded_equality(stem: str, answer: str, explanation: str) -> bool:
    """A rounded order count can cover costs without equating revenue and cost."""
    if not re.search(r"收支(?:恰好)?(?:相抵|平衡)|盈亏平衡|\b(?:exactly )?break even\b", stem):
        return False
    if re.search(r"不亏|达到或超过|不低于|覆盖(?:全部|固定)?(?:费用|成本)|或(?:有)?盈余|or more|or better|without loss|at least break even", stem):
        return False
    key = re.fullmatch(r"([1-9]\d{0,7})\s*(?:笔|单|orders?)(?:订单)?[.。]?", answer)
    if not key:
        # “N.M, therefore we need N+1” still changes an equality to a
        # threshold. A choice explicitly distinguishing the two remains valid.
        key = re.fullmatch(
            r"\d{1,8}\.\d+\s*(?:笔|单|orders?)\s*[,，].{0,44}?"
            r"(?:需要|需|取整为|need)\s*([1-9]\d{0,7})\s*(?:笔|单|orders?)[.。]?", answer
        )
        if not key or re.search(r"无法|不能|无解|不可能|不亏|至少|cannot|impossible|at least", answer):
            return False
    for part in re.split(r"[。；;!\n]", explanation):
        if (_REJECTED.search(part) or re.search(
                r"若|假设|假如|误将|误写|误用|误把|反例|错项|选项|不是|并非|\b(?:if|option|instead)\b", part)):
            continue
        # A worked solution may solve ax = b without ever writing b / a.
        # Follow only an explicitly named order count or a direct break-even
        # equation. Never apply this to a quota, price or a marginal cost.
        if (re.search(r"设\s*[xｘ]\s*(?:为|是|表示)(?:已?完成)?订单(?:数|量)|"
                      r"(?:收支(?:相抵|平衡)|订单(?:数|量)).{0,10}?(?:需|有|得|满足)|"
                      r"\blet x (?:be|denote) (?:the )?(?:number of |completed )?orders?\b",
                      explanation)
                and re.search(r"解得|求得|整数|取整|超过|向上|\b(?:solve|round|whole|integer)\b", explanation)):
            equation = re.search(
                r"(?<![0-9.a-z+*/-])(?<!\d,)([1-9]\d{0,8})\s*\*?\s*x\s*(?:=|等于)\s*([1-9]\d{0,8})(?![\d.]|\s*[+*/-])",
                part
            )
            if equation and int(equation[2]) % int(equation[1]):
                return True
        if not re.search(r"订单量|固定费用|收支|贡献|orders?|break even", part):
            continue
        for a, b in re.findall(
            r"(?<![\d.])(\d{1,9})\s*(?:(?:个?积分|元|credits?)\s*)?(?:/|除以|divided by)\s*([1-9]\d{0,8})"
            r"\s*[,，]?\s*(?:=|≈|约?等于|得|is\b)", part
        ):
            whole, remainder = divmod(int(a), int(b))
            if remainder and whole + 1 == int(key[1]):
                return True
    return False


def rationale_issue(q: dict) -> str:
    """Return a stable non-sensitive repair code for a validated question."""
    key = _fold(q["correct_id"])
    stem = _fold(q["stem"])
    options = {_fold(o["id"]): _fold(o["text"]).strip() for o in q["options"]}
    if key in options and _missing_duration(stem, options[key], q.get("evidence", [])):
        return "missing_duration"
    if key in options and _rounding_claim(q, stem, options[key]):
        return "unstated_rounding"
    if key in options and _rounded_equality(stem, options[key], _fold(q["explanation"])):
        return "rounded_equality"
    if reversed_contribution(q["explanation"]):
        return "reversed_contribution"
    proof = _fold(q["explanation"])
    if ("absolute difference" in proof
            and re.search(r"\babsolute difference\s*[:=]\s*\d+(?:\.\d+)?% *- *\d+(?:\.\d+)?% *= *- *[1-9]\d* percentage points?\b", proof)
            and not _NON_ASSERTION.search(proof)):
        return "negative_absolute_difference"
    distractors = {text for label, text in options.items() if label != key}
    # Compatibility normalisation would turn 3² into 32.
    text = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]", "^", q["explanation"])
    for sentence in _SEPARATORS.split(_fold(text)):
        sentence = sentence.strip()
        if not sentence or _NON_ASSERTION.search(sentence):
            continue
        if options.keys() <= {"a", "b", "c", "d"} and _choice_conflict(sentence, key, stem, options):
            return "rationale_choice"
        if not _REJECTED.search(sentence) and _false_equality(sentence):
            return "rationale_arithmetic"
        for match in _SUBTRACT.finditer(sentence):
            if (match["amount"] in distractors
                    and int(match["base"]) - int(match["sub"]) != int(match["amount"].split()[0])):
                return "rationale_subtraction"
    return ""
