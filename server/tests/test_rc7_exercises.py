"""Exercise scope checks using new quantities and counterexamples."""
from copy import deepcopy

import pytest

from app import practice, rationale
from app.reasoning_scope import narrow_denial, question_issue


def question(stem, key, explanation="Use the evidence."):
    return dict(stem=stem, options=[dict(id="b", text=key), dict(id="a", text="Other")],
                correct_id="b", kind="application", explanation=explanation, hint="Check the group.", evidence=[])


@pytest.mark.parametrize("proof", [
    "设x为订单数，8x等于67，解得x约为8.375，需要9笔。",
    "设 x 为完成订单数，8 × x = 67，向上取整得到9笔。",
    "固定费用67除以8，等于8.375。因此需要9笔。",
    "收支相抵需要67除以8约等于8.375笔。",
])
def test_threshold_not_equality(proof):
    q = question("要完成多少笔订单才能收支相抵？", "9笔", proof)
    assert rationale.rationale_issue(q) == "rounded_equality"
    assert practice.prepare_candidate(q, []) is None
    assert not rationale.rationale_issue(dict(q, stem="最少几笔才能不亏？"))


@pytest.mark.parametrize("proof", [
    "设x为订单数，8x等于72，解得x等于9。",
    "如果错误地令8x等于67，解得x约为8.375。正确是固定费用72除以8等于9笔。",
    "设x为订单数，8x等于67+5，解得9。",
    "设x为订单数，8x等于67.5，解得8.4375。",  # nonintegral inputs need separate review
])
def test_only_complete_integer_equations(proof):
    assert not rationale.rationale_issue(question("多少笔订单才能收支相抵？", "9笔", proof))


def test_money_proof_preserved_without_claim_about_orders():
    refs = [dict(quote="Receipts count paid items only.")]
    stem = "The shop received orders for 48 folders, 36 paid. How much revenue was collected?"
    proof = "Only paid items enter the report. The total is 36 × 4 = 144 credits."
    q = question(stem, "144 credits", proof + " The 12 unpaid orders are excluded.")
    orig = deepcopy(q)
    assert narrow_denial(q, refs) == dict(orig, explanation=proof)
    assert q == orig and narrow_denial(q, []) == orig
    for tail in ["The unpaid folders are excluded.", "The 12 unpaid orders are excluded unless settled."]:
        item = dict(q, explanation=proof + " " + tail)
        assert narrow_denial(item, refs) == item


def test_count_not_implied_by_number_of_orders():
    stem = ("A store received orders for 60 envelopes. It received payment for 8 of the unpaid orders. "
            "How many envelopes are paid now?")
    q = question(stem, "12 envelopes")
    assert question_issue(q, []) == "items_vs_orders"
    assert not question_issue(q, [dict(quote="Each order contains one envelope.")])
    assert not question_issue(dict(q, stem="Only single-item orders are accepted. " + stem), [])
    assert not question_issue(question(stem, "Unknown"), [])


SURVEY = [dict(quote="The club logged 140 survey responses."),
          dict(quote="No test results for nonattendees were recorded.")]


@pytest.mark.parametrize("extreme,event,invalid", [
    ("maximum", "failed", True), ("minimum", "passed", True),
    ("minimum", "failed", False), ("maximum", "passed", False),
])
def test_unobserved_group_bounds(extreme, event, invalid):
    q = question(f"What is the {extreme} share of all respondents who passed?", "40%",
                 f"The {extreme} share of all respondents who passed occurs if all nonattendees {event}.")
    assert (question_issue(q, SURVEY) == "population_bound") is invalid
    assert not question_issue(q, [])


def test_scope_clarification_never_changes_key():
    stem = ("140 responses, 80 attendees, 50 passed, no test results for nonattendees. "
            "What is the share of all participants who passed?")
    q = question(stem, "Unknown", "The rate in the entire group is not known.")
    assert narrow_denial(q, SURVEY) == dict(q, stem=stem.replace("all participants", "all survey respondents"))
    assert narrow_denial(q, []) == q
    conditional = dict(q, stem=stem.replace("all participants", "attendees"))
    assert narrow_denial(conditional, SURVEY) == conditional


def test_omit_only_unasked_unobserved_population_aside():
    stem = "Suppose 20 attended. What is the conditional share of attendees who passed?"
    proof = "Among attendees, 8 passed. Thus 8/20 = 40%."
    tail = " The overall rate is unknown because nonattendees have missing outcomes."
    q = question(stem, "40%", proof + tail)
    assert narrow_denial(q, SURVEY) == dict(q, explanation=proof)
    both = dict(q, stem=stem + " Also explain the overall rate.")
    assert narrow_denial(both, SURVEY) == both
