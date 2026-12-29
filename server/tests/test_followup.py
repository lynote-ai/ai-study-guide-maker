"""Generalized failure pairs for offline review. No holdout questions or live calls."""
import pytest

from app.practice import supply_premises
from app.rationale import rationale_issue
from app.teaching import unsupported_claim
from app.validation import validate_lesson


def check(text, source="Groups of 5 and 15 scored 56 and 80 respectively."):
    return validate_lesson(text + "\n> " + source, "Review the result.", [{"quote": source}])


@pytest.mark.parametrize("text", [
    "(5 * 56 + 15 * 80) / (5 + 15) = (280 + 1200) / 20 = 1480 / 20 = 74.",
    "(5 × 56 + 15 × 80) ÷ (5 + 15) = (280 + 1200) ÷ 20 = 74.\nMean: 74.",
    "5 × 56 + 15 × 80 = 280 + 1200 = 1480.",
    "(5 + 15) * 80 = 20 * 80 = 1600.",
])
def test_valid_reductions(text):
    assert not check(text)


@pytest.mark.parametrize("text", [
    "(5 * 56 + 15 * 80) / (5 + 15) = (279 + 1201) / 20 = 74.",
    "(5 * 56 + 15 * 80) / (5 + 15) = (280 + 1200) / 21 = 74.",
    "5 * 56 + 15 * 80 = 280 + 1200 = 1481.",
    "5 * 56 + 15 * 80 = 280 + 1200 = 1480.\nUse 1200.",
    "5 * 56 + 15 * 80 = 280 + 1200 = 1480.\nUse 280.",
    "5 * 56 + 15 * 80 = 280 + 1200.",
    "5 * 56 + 15 * 80 = 1200 + 280 = 1480.",
    "5 * 56 + 15 * 80 = 280 + 1200 = 280 + 1200 = 1480.",
    "5 * 56 + 15 * 80 = 280 + 1200 = 1480 = 1440 + 40 = 1480.",
    "5 * 56 + 15 * 80 = 280 + 1200 = 1480 / 0 = 1480.",
    "(5 + 15) * 81 = 20 * 81 = 1620.",
])
def test_invented_operand_and_false_reductions(text):
    assert check(text)


def test_subtotals_in_percent_ratio():
    assert not check("(50% - 40%) / 40% = 10% / 40% = 0.25.", "40% and 50%.")


SIZES = "甲班共有5名学生，测验平均分为56分。\n乙班有15名学生，测验平均分为80分。"
CONTEXT = "两班学生均完成同一试卷，分组没有交叉。"
CLAIM = "总分数未知，无法直接计算加权平均分。"


@pytest.mark.parametrize("source,claim,expected", [
    (SIZES + CONTEXT, CLAIM, True),
    (SIZES + CONTEXT, "We cannot determine the weighted average.", True),
    (SIZES + CONTEXT, "无法计算中位数。", False),
    (SIZES + CONTEXT, "如果缺少人数，无法直接计算加权平均分。", False),
    (SIZES + CONTEXT, "仅凭两班均分无法计算加权平均分。", False),
    (SIZES, CLAIM, False),
    (SIZES + CONTEXT + "分数经过四舍五入。", CLAIM, False),
    (SIZES.splitlines()[0] + CONTEXT, CLAIM, False),
])
def test_contradiction_requires_sufficient_support(source, claim, expected):
    assert unsupported_claim(claim, [{"quote": source}]) is expected


@pytest.mark.parametrize("claim,expected", [
    ("Submit the request before 16:00 on the day of use.", True),
    ("You must submit on the day of entry.", True),
    ("使用当天请提交申请。", True),
    ("使用当天不能提交申请。", False),
    ("Do not submit on the day of use.", False),
    ("Submit the request on the previous day.", False),
    ("Apply on the day of use?", False),
    ("Submit your application before 16:00 on the day before the event.", False),
])
def test_day_shift(claim, expected):
    assert unsupported_claim(claim, [{"quote": "必须在使用日前一天提交申请。"}]) is expected


@pytest.mark.parametrize("stem,answer,explanation,flag", [
    ("多少笔订单收支相抵？", "6笔", "固定费用为27，27 ÷ 5 = 5.4，所以要6笔。", True),
    ("多少笔订单收支相抵？", "6笔", "固定费用为30，30 ÷ 5 = 6。", False),
    ("至少多少笔不亏？", "6笔", "固定费用为27，27 ÷ 5 = 5.4，向上取整。", False),
    ("多少笔订单收支相抵？", "无法恰好相抵", "固定费用27 ÷ 5 = 5.4。", False),
])
def test_exact_vs_minimum(stem, answer, explanation, flag):
    q = dict(stem=stem, correct_id="a", explanation=explanation,
             options=[{"id": "a", "text": answer}, {"id": "b", "text": "1笔"}])
    assert (rationale_issue(q) == "rounded_equality") == flag


def test_a_ban_does_not_override_an_advance_deadline():
    source = [{"quote": "请在使用日前一天提交申请。使用当天不得提交申请。"}]
    assert unsupported_claim("使用当天提交申请。", source)
    assert not unsupported_claim("使用当天不能提交申请。", source)


@pytest.mark.parametrize("explanation,flag", [
    ("固定费用10，每笔贡献3，10/3≈3.33，取整为4笔。", True),
    ("固定费用10，每笔贡献3，10/3约等于3.33，取整为4笔。", True),
    ("固定费用12，每笔贡献3，12/3=4。若固定费用误写为10，则10/3=3.33，向上取整也是4。", False),
])
def test_rejected_example_does_not_override_key(explanation, flag):
    q = dict(stem="多少笔订单能收支相抵？", correct_id="a", explanation=explanation,
             options=[{"id": "a", "text": "4笔"}, {"id": "b", "text": "1笔"}])
    assert (rationale_issue(q) == "rounded_equality") == flag


@pytest.mark.parametrize("stem,extra,locator,append", [
    ("How many jobs remain?", "There were no cancellations.", "A", True),
    ("How many jobs remain?", "There were no cancellations.", "B", False),
    ("How many jobs remain?", "If there were no cancellations, they would wait.", "A", False),
    ("How many jobs remain after three cancellations?", "There were no cancellations.", "A", False),
    ("What was completed first?", "There were no cancellations.", "A", False),
    ("How many boxes are available from stock?", "No other stock moved.", "A", True),
    ("队列还剩多少任务？", "期间没有取消。", "A", True),
    ("库存中剩余多少箱？", "无其他出入库。", "A", True),
])
def test_review_context_is_scoped_and_idempotent(stem, extra, locator, append):
    first = dict(quote="See the queue and stock data. 队列与库存。", locator="A", source_name="item")
    second = dict(quote=extra, locator=locator, source_name="item")
    q = dict(stem=stem, explanation="Apply the rule.", evidence=[first])
    result = supply_premises(q, [first, second])
    assert result["evidence"] == ([first, second] if append else [first])
    assert result == supply_premises(result, [first, second])
    assert q["evidence"] == [first]
