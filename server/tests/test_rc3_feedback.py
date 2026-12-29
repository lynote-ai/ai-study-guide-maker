"""The student gets a proof, not speculation about their mistakes."""
from copy import deepcopy

import pytest

from app import feedback, practice, teaching, writing


def item(text, answer="27"):
    return dict(kind="application", stem="How many are left?", explanation=text,
                hint="Count the two groups.", correct_id="b", options=[
                    dict(id="a", text="24"), dict(id="b", text=answer), dict(id="c", text="8")
                ], evidence=[dict(quote="The original count is 35.", source_name="notes", locator="1")])


PROOF = "Take away the eight broken cups. 35 - 8 = 27."
TAIL = " Option a ignores one removal. Option c confuses removed and remaining amounts."


@pytest.mark.parametrize("prefix,tail,key", [
    (PROOF, TAIL, "27"),
    ("从35件中扣除8件，剩余件数为35 - 8 = 27件。", "选项a错误地漏掉了一个条件，选项c误将扣除的件数当成了剩余数量。", "27件"),
    ("The share is calculated as 6 ÷ 8 = 75%.", " Option A mistakenly uses the full population.", "75%"),
    ("Use the unit price. 105 / 6 = 17.5 credits.", " Choice c ignores the denominator.", "17.5 credits"),
])
def test_only_detach_trailing_speculation(prefix, tail, key):
    q = item(prefix + tail, key)
    before = deepcopy(q)
    assert feedback.focused_solution(q) == prefix
    assert q == before


@pytest.mark.parametrize("s", [
    "Option a is incorrect. " + PROOF,
    PROOF + " Option a ignores the rule. A minimum charge also applies.",
    PROOF + " Option b is incorrect.",
    PROOF + " Option c is shorter.",
    PROOF + " Option c ignores the stated exception. However the unit may differ.",
    PROOF + " Option c is incorrect unless the number is revised.",
    "Add the amounts together. 250 + 20 = 270." + TAIL,
    "The only supported result is 13.27." + TAIL,
    "The share is 27% because the raw counts differ." + TAIL,
    "After the subtraction we have 7 - 34 = -27." + TAIL,
    "Pick the two relevant groups. Option c uses an old figure.",
    "The count is not 27 because one broke." + TAIL,
    "The number of chairs is still unknown." + TAIL,
])
def test_keep_contrasts_corrections_or_incomplete_prefix(s):
    assert feedback.focused_solution(item(s)) == s


def test_wrong_statement_rejected_before_any_shortening():
    q = item(PROOF + " Option c is correct.")
    assert practice.prepare_candidate(q, []) is None


def test_negative_stem_is_not_shortened():
    q = item(PROOF + TAIL)
    q["stem"] = "Which calculation is incorrect?"
    assert feedback.focused_solution(q) == q["explanation"]


def test_one_explicit_reference_resolves_without_inventing_a_source():
    q = item("Count the removals (p2) and the opening quantity (p1). Ignore (p99).")
    p1 = dict(q["evidence"][0], pid="p1")
    p2 = dict(p1, quote="Eight were broken.", pid="p2")
    changed = practice.supply_premises(q, [p1, p2])
    assert changed["evidence"] == [writing._cite(p1), writing._cite(p2)]
    assert len(q["evidence"]) == 1
    assert practice.supply_premises(changed, [p1, p2]) == changed
    assert feedback.cite_explicit_refs(q, [p1, p2, p2]) == q


@pytest.mark.parametrize("checks", [
    ["fits", "fits", "out"], ["out", "fits"], ["out", "fits", "unsure"], None,
    ["out", "fits", "out", "out"], ["out", "out", "fits"], "fits", [0, 1, 0],
])
def test_detailed_solver_cannot_disagree_with_its_key(checks):
    q = item(PROOF)
    sol = dict(matches=["b"], point_ids=["p1"], option_checks=checks)
    assert teaching._verified_answer(q, sol, {"p1": q["evidence"][0]}) is None


def test_detailed_solver_uses_original_array_order_not_letter_order():
    q = item(PROOF)
    q["options"] = [q["options"][1], q["options"][2], q["options"][0]]
    reply = dict(matches=["b"], point_ids=["p1"], option_checks=["fits", "out", "out"])
    assert teaching._verified_answer(q, reply, {"p1": q["evidence"][0]}) == q
