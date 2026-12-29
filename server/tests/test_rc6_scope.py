from copy import deepcopy

import pytest

from app.feedback import method_hint
from app.reasoning_scope import narrow_denial, question_issue
from app.teaching import unsupported_claim


def facts(*s):
    return [dict(quote=t) for t in s]


@pytest.mark.parametrize("s,bad", [
    ("报名时间未说明，故收费方式仍不变。", True),
    ("通知未说明费用，因此收费规则不变。", True),
    ("费用不变，尽管没有说明。", True),
    ("Fees are unspecified, so fees remain unchanged.", True),
    ("The notice does not mention fees. Therefore prices did not change.", True),
    ("通知未说明费用，不能推断收费规则不变。", False),
    ("未说明收费规则是否保持不变。", False),
    ("费用不变吗？", False),
    ("若收费规则不变，则按旧标准。", False),
    ("Whether fees remain unchanged is unknown.", False),
    ("Unknown fees do not imply rates remain unchanged.", False),
    ("No mention of fees. Are fees unchanged?", False),
])
def test_local_uncertainty(s, bad):
    evidence = facts("通知未说明收费方式。", "Payment methods are unspecified.")
    assert unsupported_claim(s, evidence) == bad


def test_confirmed_price_not_blocked_when_other_details_missing():
    assert not unsupported_claim("收费规则不变。", facts("通知未说明资格。", "收费规则不变。"))


@pytest.mark.parametrize("s,bad", [
    ("Partial periods cannot be charged because there is no rounding rule.", True),
    ("The price is unknown, so partial hours may not be billed.", True),
    ("Only complete half hours are charged.", True),
    ("Partial hours are free.", True),
    ("不足一小时不计费。", True),
    ("The price for a partial period is unknown.", False),
    ("We cannot determine whether partial hours are free.", False),
    ("It does not mean partial hours are free.", False),
    ("If partial hours are free, subtract the remainder.", False),
    ("Are partial hours free?", False),
    ("不能推断不足一小时不计费。", False),
])
def test_partial_unit_handling(s, bad):
    assert unsupported_claim(s, facts("The tariff gives no rounding rule.", "未规定零头处理。")) == bad


def test_explicit_free_partial_unit_preserved():
    assert not unsupported_claim("Partial hours are free.", facts("No rounding rule. Partial hours are free."))


@pytest.mark.parametrize("statement,bad", [
    ("The latest allowable start time is the closing time minus the maximum duration.", True),
    ("To find the latest start time, subtract the maximum duration from closing time.", True),
    ("For the full slot, the latest start time is closing time minus maximum duration.", False),
    ("The latest start time is not the closing time minus the maximum duration.", False),
    ("If you need the maximum duration, subtract it from closing time.", False),
])
def test_upper_bound_is_not_a_required_duration(statement, bad):
    evidence = facts("A slot lasts at most three hours.", "All bookings must end by closing.")
    assert unsupported_claim(statement, evidence) == bad


def item(stem, answer, proof, hint="Trace the steps."):
    return dict(stem=stem, correct_id="b", options=[dict(id="b", text=answer)], explanation=proof, hint=hint)


@pytest.mark.parametrize("word", ["净利润", "净收入", "净收益"])
def test_reverse_division_without_revealing_answer(word):
    q = item("要完成多少单才能保本？", "12", "固定费用除以单位贡献。", f"先算每单{word}，再除以固定成本。")
    assert "除以固定成本" not in method_hint(q)
    good = dict(q, hint=f"用固定成本除以每单{word}。")
    assert method_hint(good) == good["hint"]


def test_keep_only_supported_group_comparison():
    proof = ("The conditional share uses the subgroup size as the denominator, "
             "the overall share uses the entire group size as the denominator.")
    aside = " In the example the share of all students who passed is 40%."
    q = item("What is the difference between a conditional share and a population share?",
             "Different denominators", proof + aside)
    before = deepcopy(q)
    refs = facts("There are no test results for non-attendees.")
    assert question_issue(q, refs) == "unknown_complement"
    assert narrow_denial(q, refs)["explanation"] == proof
    assert narrow_denial(q, facts("All students were tested.")) == before
    assert q == before


def test_keep_fifo_proof_without_false_reason():
    proof = "The oldest jobs are completed first."
    aside = " No durations are recorded (p7), so duration is irrelevant."
    q = item("Which job is completed first under FIFO?", "Oldest", proof + aside)
    assert narrow_denial(q, facts("Jobs are handled in arrival order."))["explanation"] == proof
    assert narrow_denial(q, facts("The order is unspecified.")) == q
