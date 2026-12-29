from copy import deepcopy

import pytest

from app.rationale import clarify_threshold, rationale_issue
from app.contribution import reversed_contribution


def quiz():
    facts = ["每笔已完成订单收取16个积分。", "每笔完成订单消耗三个积分，取消订单没有收支。", "当天还需支付33个积分的固定费用。"]
    return dict(kind="application", evidence=[dict(quote=q, source_name="record") for q in facts],
                stem="假设每笔已完成订单的收入变为11个积分，消耗变为5个积分，固定费用仍为33个积分，且没有取消订单。要收支相抵，至少需要完成多少笔订单？",
                options=[dict(id=k, text=f"{v}笔") for k, v in zip("abc", [5, 6, 7])], correct_id="b",
                explanation="每笔已完成订单的净贡献是11减5等于6个积分。固定费用是33个积分。收支相抵所需订单量是33除以6等于5.5，但订单量必须是整数，所以至少需要6笔订单才能覆盖固定费用。")


def test_only_rewords_proved_minimum():
    q = quiz()
    old = deepcopy(q)
    assert rationale_issue(q) == "rounded_equality"
    out = clarify_threshold(q)
    assert q == old and "不亏损" in out["stem"]
    assert {**out, "stem": old["stem"]} == old
    assert not rationale_issue(out)


def test_retained_cost_and_rounded_proof():
    q = quiz()
    q["stem"] = "假设当天固定费用为33个积分，但每笔已完成订单的收入改为10个积分，消耗不变。要收支相抵，至少需要完成多少笔订单？"
    q["correct_id"] = "a"
    q["explanation"] = ("每笔已完成订单的净贡献是10减3等于7个积分。固定费用为33个积分。设x为订单数，则7x等于33，解得x等于33除以7，约等于4.714。"
                        "由于订单数必须是整数，至少需要5笔才能超过固定费用，因为4笔的净贡献是28个积分，不足以支付33个积分。")
    assert "不亏损" in clarify_threshold(q)["stem"]
    q["explanation"] = q["explanation"].replace("4.714", "4.715")
    assert clarify_threshold(q) is q and rationale_issue(q)


@pytest.mark.parametrize("old,new", [("覆盖固定费用", "恰好相抵"), ("5.5", "5.6"), ("减5", "减4")])
def test_do_not_rescue_wrong_explanation(old, new):
    q = quiz()
    q["explanation"] = q["explanation"].replace(old, new)
    assert clarify_threshold(q) is q and rationale_issue(q)


def test_wrong_key_or_missing_premise():
    q = quiz()
    assert clarify_threshold(dict(q, correct_id="a"))["stem"] == q["stem"]
    assert clarify_threshold(dict(q, evidence=[]))["stem"] == q["stem"]


@pytest.mark.parametrize("stem", ["至少几笔才能不亏？", "最少几笔可以覆盖成本？", "多少笔能做到收支相抵或有盈余？"])
def test_explicit_coverage(stem):
    assert not rationale_issue(dict(quiz(), stem=stem))


@pytest.mark.parametrize("text,issue", [
    ("为求收支相抵的订单量，先确定每笔订单的净贡献，再除以固定费用。", True),
    ("计算盈亏平衡点时，净收益÷固定成本。", True),
    ("To break even, divide the unit contribution by fixed costs.", True),
    ("求订单量，用固定费用除以每笔的净贡献。", False),
    ("保本不能用净贡献除以固定费用。", False),
    ("净贡献除以固定费用，得到已覆盖的比例。", False),
    ("To break even, divide fixed costs by contribution per unit.", False),
])
def test_division_direction(text, issue):
    assert reversed_contribution(text) is issue
