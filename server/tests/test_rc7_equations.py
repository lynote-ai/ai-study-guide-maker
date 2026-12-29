"""Local, ordered proofs for explicit equations. No inferred arithmetic."""

import pytest

from app.validation import validate_lesson


def issues(source, prose, summary="Check both quantities."):
    points = [{"quote": source}]
    return validate_lesson(prose + "\n\n> " + source, summary, points)


@pytest.mark.parametrize("prose", [
    "14 − 4 = 10。设数量为x，10x=70，解得x=7。",
    "14减去4，等于10。10x = 70。解得x = 7。",
    "14-4=10. 10n = 70, so n = 7.",
    "14-4=10. 10 * n = 70; therefore, n = 7.",
    "14-4=10. 10x=70 → x=7.",
    "14-4=10。70除以10，结果是7笔。",
    "14 minus 4 equals 10. 70 divided by 10 is 7.",
])
def test_linear_proof_needs_explicit_operands_and_same_variable(prose):
    assert not issues("Numbers are 70, 14 and 4.", prose, "Result: 7.")


@pytest.mark.parametrize("prose", [
    "10x = 70，解得x = 10。",
    "10x = 70，解得n = 7。",
    "10x = 70，解得n = 70。",
    "10x = 70，解得x = 7公斤。",
    "10x = 70，解得x = 70元。",
    "10x = 70，解得x = 7 + 1。",
    "10x = 70，解得x = 7%。",
    "10x = 70, so x = 7.1.",
    "10x = 70, so x = 7e2.",
    "10x = 70, so x = 7. Then 7 + 10 = 19.",
    "10x = 70, so x = 7. The cost is 42.",
    "10y = 70, so x = 7.",
    "0x = 70, so x = 7.",
    "10x = 71, so x = 7.1.",
    "35x = 70, so x = 2.",
    "10x = 70. The answer must be 7.",
    "The result is 7. 10x = 70, so x = 7.",
    "100 + 10x = 70, so x = 7.",
    "Suppose 10x = 70, so x = 7.",
    "10x=70，解得x=7。这个计算假设所有订单都能完成。",
    "用单笔净贡献除以固定费用求收支相抵的订单数。",
    "净收益（收入扣除消耗）除以固定成本得到盈亏平衡的订单数。",
])
def test_no_unproved_or_misleading_solution(prose):
    assert issues("The available quantities are 10 and 70.", prose)


def test_correct_direction_and_warning_are_allowed():
    assert not issues("固定费用和单笔净贡献。", "收支相抵时，固定费用除以单笔净贡献得到所需笔数。")
    assert not issues("固定费用和单笔净贡献。", "不要将单笔净贡献除以固定费用来计算收支相抵的笔数。")


@pytest.mark.parametrize("prose", [
    "There were 48 nonattendees (80 total respondents minus 32 attendees).",
    "48 non-attendees (80 total minus 32 attendees) had no results recorded.",
    "80 minus 32, which equals 48.",
    "80 minus 32 equals 48.",
])
def test_complete_subtraction(prose):
    assert not issues("80 respondents, 32 attendees.", prose, "48 were absent.")


@pytest.mark.parametrize("prose", [
    "The remaining 48 are nonattendees.",
    "48 nonattendees (total minus 32 attendees).",
    "48 nonattendees (80 total minus attendees).",
    "48 nonattendees (80 total credits minus 32 attendees).",
    "48 nonattendees (80 total respondents minus 32 members).",
    "48 respondents (80 total respondents minus 32 attendees).",
    "48 nonattendees (32 total respondents minus 80 attendees).",
    "48 nonattendees (81 total respondents minus 33 attendees).",
    "32 nonattendees (80 total respondents minus 32 attendees).",
    "80 miles minus 32 minutes equals 48.",
    "80 minus 32 equals 48 minutes.",
    "80 minus 32 equals 32.",
    "We counted 48. We subtract 80 minus 32 equals 48.",
])
def test_complement_is_not_inferred_from_a_pool_of_numbers(prose):
    assert issues("80 respondents, 32 attendees.", prose)


def test_spoken_ratio_requires_exact_conversion_without_releasing_fraction_parts():
    source = "30 of 40 passed."
    statement = "30 divided by 40, which equals 3/4 or 75%."
    assert not issues(source, statement)
    assert issues(source, statement, "Four groups of 3.")
    assert issues(source, statement.replace("75%", "74%"))
    assert issues(source + " Unrelated fee: 74%.", statement.replace("75%", "74%"))
    assert issues(source, statement.replace("3/4", "4/3"))
