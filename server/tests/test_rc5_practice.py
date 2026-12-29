"""Deterministic guards must preserve legitimate hypotheses and complete proofs."""
from copy import deepcopy

import pytest

from app import feedback, practice
from app.rationale import rationale_issue
from app.reasoning_scope import question_issue


def quiz(stem, key, proof="Use the supplied conditions.", hint="Identify the relevant rule.", facts=()):
    return dict(
        kind="application", stem=stem, correct_id="b", explanation=proof, hint=hint,
        options=[dict(id="a", text="Other"), dict(id="b", text=key)],
        evidence=[dict(quote=t, locator="L1", source_name="notes") for t in facts],
    )


@pytest.mark.parametrize("line,invalid", [
    ("Two hours. So the charge is 12 credits.", True),
    ("A discount applies. The final charge is 9.75 credits.", True),
    ("Therefore, the answer equals 8 credits.", True),
    ("因此费用是９ credits。", True),
    ("The total charge is 6.00 credits.", False),
    ("The charge is 12 credits. After the refund it is 6 credits.", False),
    ("The cost is 6.00 dollars.", False),
    ("If the rate doubled, the cost is 12 credits.", False),
    ("The charge is not 12 credits.", False),
    ("The charge is 12 credits per minute.", False),
    ("The price is 12 credits before the discount.", False),
    ("The balance is 12 credits.", False),
    ("Option a incorrectly claims that the charge is 12 credits.", False),
])
def test_same_unit_final_conclusion(line, invalid):
    q = quiz("What is the charge?", "6 credits", line)
    q["options"][0]["text"] = "12 credits"
    assert feedback.inconsistent_conclusion(q) is invalid


def test_do_not_swap_the_key_to_rescue_bad_question():
    q = quiz("应付多少钱？", "12元", "首段免费。因此费用是6元。")
    before = deepcopy(q)
    assert practice.prepare_candidate(q, []) is None
    assert q == before


def test_nonmonetary_target_with_charges_in_the_solution():
    q = quiz("How many credits remain?", "15 credits", "The price is 20 credits.")
    assert not feedback.inconsistent_conclusion(q)


@pytest.mark.parametrize("ask,key,flag", [
    ("What share of all respondents passed?", "13/40", True),
    ("What is the pass rate among all survey respondents?", "32.5%", True),
    ("What is the pass rate for all surveyed employees?", "0.325", True),
    ("What fraction of all students passed?", "13 out of 40", True),
    ("What share of all respondents who passed can be inferred?", "Unknown", False),
    ("What share of all respondents attended and passed?", "32.5%", False),
    ("What is the minimum share of all respondents who passed?", "32.5%", False),
    ("If no others passed, what share of all respondents passed?", "32.5%", False),
    ("If 4 nonattendees passed, what share of all respondents passed?", "17/40", False),
    ("What share of attendees passed?", "65%", False),
])
def test_a_subset_is_not_the_population(ask, key, flag):
    stem = ("Only 20 of 40 respondents attended. Of those who attended, 13 passed. "
            "The school recorded no results for nonattendees. " + ask)
    q = quiz(stem, key)
    assert (question_issue(q, []) == "unknown_complement") == flag


@pytest.mark.parametrize("key,details,flag", [
    ("19/50", "全体受访者通过率是多少？", True),
    ("38%", "所有员工的通过率为多少？", True),
    ("38%", "若其余员工均未通过，所有员工的通过率为多少？", False),
    ("无法判断", "所有员工的通过率为多少？", False),
])
def test_proportions_in_chinese(key, details, flag):
    q = quiz("在参训者中有19人通过。未参训者的成绩未知。" + details, key)
    assert (question_issue(q, []) == "unknown_complement") == flag


@pytest.mark.parametrize("proof,flag", [
    ("The pass rate among all students is 20%.", True),
    ("If all others fail, the pass rate among all students is 20%.", False),
    ("The pass rate among all students could be 20%.", False),
])
def test_possible_endpoint_is_not_a_measured_rate(proof, flag):
    q = quiz("Among participants, 8 passed. Is a total of 20% consistent?", "Yes", proof)
    assert bool(question_issue(q, [dict(quote="There are no results for non-participants.")])) == flag


@pytest.mark.parametrize("extra,flag", [
    ("", True),
    (" Each order contains just one pin.", False),
    (" Each pin was a separate order.", False),
])
def test_order_quantity_and_item_count(extra, flag):
    stem = "We received orders for 25 pins. Only 21 pins were paid for." + extra
    q = quiz(stem + " What is the number of unpaid orders?", "4")
    assert (question_issue(q, []) == "items_vs_orders") == flag


def test_record_entry_and_event_are_distinct():
    q = quiz("The score was entered on a different day. Does the player qualify?",
             "No, because this score is from a different day.")
    facts = [dict(quote="The log lists scores from the event day only.")]
    assert question_issue(q, facts) == "entry_date"
    assert not question_issue(q, facts + [dict(quote="The result must be entered on the event day.")])
    assert not question_issue(dict(q, stem="The test was taken on a different day."), facts)


def test_closing_time_alone_does_not_establish_opening():
    q = quiz("We plan to visit the gallery at 12:15. Is that possible?",
             "The gallery will be open at the planned time.")
    facts = [dict(quote="The gallery closes at 14:30. No opening hours are listed.")]
    assert question_issue(q, facts) == "opening_unknown"
    assert not question_issue(q, facts + [dict(quote="The gallery opens at 10:00.")])
    assert not question_issue(dict(q, stem="What is the closing time?"), facts)


@pytest.mark.parametrize("ask,key,expected", [
    ("How much will be charged?", "14 credits", "missing_duration"),
    ("How much will be charged?", "0 credits", "unstated_rounding"),
    ("How much will be charged?", "It depends on the actual time used.", ""),
    ("How many credits are charged for the full second hour?", "7 credits", ""),
    ("Assume only full hours count. What is the maximum fee?", "0 credits", ""),
])
def test_missing_duration_or_tariff(ask, key, expected):
    if expected == "unstated_rounding":
        proof = "The tariff gives no rounding rule, so no charge."
    elif expected == "missing_duration":
        proof = "Count two billed hours at seven credits each."
    elif "full second hour" in ask:
        proof = "The full second hour is a subsequent hour, so it costs seven credits."
    elif "only full" in ask:
        proof = "Closing leaves less than a complete paid hour after the free first hour."
    else:
        proof = "The actual end time was not specified."
    start = "13:15" if "full second hour" in ask else "14:10"
    q = quiz(f"A rental starts at {start}. " + ask, key, proof,
             facts=["The first hour is free. Each subsequent hour costs 7 credits.",
                    "The store closes at 16:00. There is no rounding rule."])
    assert rationale_issue(q) == expected


def test_duration_given_but_unsupported_rounding_still_rejected():
    q = quiz("A slot lasts 70 minutes. How much is charged?", "0 credits",
             "The tariff gives no rounding rule, so no charge.",
             facts=["The first hour is free. Each subsequent hour costs 9 credits.",
                    "There is no rounding rule."])
    assert rationale_issue(q) == "unstated_rounding"


def test_exact_equality_is_not_rounded_up():
    stem = "需要多少笔订单才能收支相抵？"
    proof = "固定费用25，净贡献为6，25÷6≈4.17笔，向上取整为5笔。"
    q = quiz(stem, "4.17笔，但必须为整数，因此需要5笔", proof)
    assert rationale_issue(q) == "rounded_equality"
    assert not rationale_issue(dict(q, stem="最少多少笔才能不亏？"))
    assert not rationale_issue(quiz(stem, "无法恰好相抵，5笔可不亏", proof))


@pytest.mark.parametrize("stem,hint,forbidden", [
    ("要完成多少笔订单才能收支平衡？", "先求每笔净贡献，再除以固定成本。", "除以固定成本"),
    ("How many units break even?", "Compute unit margin, then divide by fixed costs.", "divide by fixed costs"),
    ("片段长度是多少？从下标0开始，停止下标不读取。", "长度等于停止下标。", "长度等于停止下标"),
    ("下标从2开始，停止位置不读取，长度多少？", "停止下标减去起始下标再加1。", "加1"),
    ("Which jobs go first?", "Recall first-in, first-out.", "first-in"),
    ("替换哪条记录？", "根据先进先出原则判断。", "先进先出"),
    ("What does the negative gap indicate?", "Recall: negative = underestimation.", "underestimation"),
    ("What does the revision do?", "Look for the action in the revision: cancellation.", "cancellation"),
    ("这个读数表示什么？", "回想两种状态的定义：空白才是未记录。", "未记录"),
])
def test_hint_rewrite_is_local_and_idempotent(stem, hint, forbidden):
    q = quiz(stem, "Other result", hint=hint)
    original = deepcopy(q)
    revised = feedback.method_hint(q)
    assert revised and forbidden not in revised and revised == feedback.method_hint(dict(q, hint=revised))
    assert q == original


@pytest.mark.parametrize("stem,hint", [
    ("需要多少笔才能收支平衡？", "先算净贡献，再用固定费用除以净贡献。"),
    ("需要多少笔才能收支平衡？", "不要用每笔净贡献除以固定费用。"),
    ("How many units break even?", "Divide the fixed cost by the contribution per unit."),
    ("How many units break even?", "Never divide the contribution by fixed costs."),
    ("下标从2开始，停止位置不读取，长度多少？", "停止下标减1，用最后下标减起始下标再加1。"),
    ("What does this rule mean?", "Recall what happens: if a task is added, what changes?"),
    ("What is the difference?", "Read the two recorded times 12:05 and 12:10."),
])
def test_valid_strategy_preserved(stem, hint):
    assert feedback.method_hint(quiz(stem, "Unknown", hint=hint)) == hint


def test_two_distinct_units_require_two_results_before_cutting_speculation():
    claim = "The change is 8 percentage points and the relative increase is 40%."
    prefix = "The change is 28% - 20% = 8 percentage points. The relative change is 8 / 20 = 40%."
    suffix = " Option a incorrectly uses a different starting rate."
    q = quiz("Which statement is correct?", claim, prefix + suffix)
    assert feedback.focused_solution(q) == prefix
    incomplete = prefix.replace("percentage points", "%") + suffix
    assert feedback.focused_solution(dict(q, explanation=incomplete)) == incomplete
