"""Premise selection can suggest context, never approve a question."""
from copy import deepcopy

import pytest

from app.premises import cite_missing_premise


def ref(quote, **updates):
    return {"quote": quote, "source_name": "lecture.txt", "locator": "p.3", **updates}


def exercise(explanation, stem="Which statement follows?"):
    first = ref("The published register covers the spring season.")
    return {**first, "evidence": [first], "stem": stem, "explanation": explanation,
            "correct_id": "one", "hint": "Consult the register."}


@pytest.mark.parametrize(("rule", "explanation"), [
    ("Count active members only.", "We use active members only. Guest tickets do not count."),
    ("A fixed fee of 6 tokens applies.", "The fixed fee remains payable."),
    ("本次活动有固定成本。", "先将固定成本单列。"),
    ("移交书未记载迁址缘由。", "迁址原因未知，不能只凭时间先后来推断。"),
    ("展览记录未披露实收金额。", "实收金额未披露。"),
    ("The appendix lists no delivery times.", "The lack of a delivery time is relevant."),
    ("Bookings may last at most three hours.", "The maximum three-hour duration includes setup."),
    ("每轮最多15分钟。", "本轮时间上限为１５分钟。"),
    ("The recovery ratio equals recovered mass divided by total mass.", "Compute the recovery ratio."),
])
def test_specific_markers_offer_only_verbatim_support(rule, explanation):
    q = exercise(explanation)
    points = [dict(q["evidence"][0], pid="p1"), ref("The office opens late.", pid="p2"),
              ref(rule, name="Do not expose metadata", pid="p3")]
    snapshot = deepcopy((q, points))
    revised = cite_missing_premise(q, points)
    assert revised == {**q, "evidence": [q["evidence"][0], ref(rule)]}
    assert (q, points) == snapshot
    assert cite_missing_premise(revised, points) == revised


def test_definitions_follow_existing_references_in_source_order():
    q = exercise("A positive balance remains.", "What is the net balance?")
    a = ref("A positive balance indicates a surplus.")
    b = ref("The net balance equals receipts minus expenditure.")
    c = ref("No reservations are accepted.")
    q["evidence"].append(c)
    points = [a, c, b, q["evidence"][0]]
    proposed = cite_missing_premise(q, points)
    assert proposed["evidence"] == [*q["evidence"], a, b]
    assert proposed["quote"] == q["quote"]


@pytest.mark.parametrize(("rule", "explanation"), [
    ("Count active members only.", "Count active members."),
    ("Count active members only.", "Count inactive members only."),
    ("The policy does not count active members only.", "Count active members only."),
    ("The draft counts active members only.", "Count active members only."),
    ("If we counted active members only, would this change?", "Count active members only."),
    ("免收固定费用。", "固定费用另计。"),
    ("本年度固定费用为三元。", "不再计入固定费用。"),
    ("展览记录未披露实收金额。", "门票数量未知。"),
    ("A maximum of 3 hours.", "The maximum 3-minute period includes setup."),
    ("At most 3 hours.", "At most 13 hours."),
    ("The recovery ratio is 6%.", "The recovery ratio is listed."),
    ("The ratio equals 6%.", "The ratio was corrected."),
    ("The recovery ratio equals 6%.", "The recovery ratios differ."),
])
def test_weak_or_contradictory_matches_do_not_add_context(rule, explanation):
    q = exercise(explanation)
    assert cite_missing_premise(q, [*q["evidence"], ref(rule)]) == q


@pytest.mark.parametrize("updates", [
    {"locator": "p.4"}, {"source_name": "other.txt"}, {"source_name": ""},
    {"locator": "  "}, {"material_id": 23},
])
def test_scope_and_provenance(updates):
    q = exercise("The fixed charge applies.")
    points = [dict(q["evidence"][0], material_id=22),
              ref("A fixed charge applies.", **{"material_id": 22, **updates})]
    assert cite_missing_premise(q, points) == q


def test_avoid_ambiguous_or_unverified_evidence():
    q = exercise("The fixed fee applies.")
    a, b = ref("Last season had a fixed fee."), ref("A fixed fee applies this season.")
    assert cite_missing_premise(q, [*q["evidence"], a, b]) == q
    assert cite_missing_premise(q, [a, ref("Another fact.")]) == q
    assert cite_missing_premise(q, [*q["evidence"], a, {}]) == q
    assert cite_missing_premise(q, [*q["evidence"], a, a]) == q
    other = ref("Supplement.", source_name="supplement.txt")
    assert cite_missing_premise(q, [*q["evidence"], other, b])["evidence"][-1] == b


def test_excess_candidates_require_review_instead_of_citing_everything():
    q = exercise("The fixed fee applies to active members only for at most three hours.")
    points = [*q["evidence"], ref("A fixed fee applies."), ref("For active members only."),
              ref("At most three hours.")]
    assert cite_missing_premise(q, points) == q
    long = [*points[:2], *(ref(str(i)) for i in range(7))]
    assert cite_missing_premise(q, long) == q
