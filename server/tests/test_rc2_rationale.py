"""High-confidence contradictions versus examples for the semantic reviewer."""

import copy

import pytest

from app.rationale import rationale_issue


def item(text, stem="How many pieces remain?"):
    return dict(
        stem=stem, correct_id="b", explanation=text,
        options=[dict(id=k, text=f"{n} pieces") for k, n in zip("abc", (5, 7, 12))],
    )


@pytest.mark.parametrize("text", [
    "Use 12 - 5 = 9 pieces.",
    "正确结果是7。其余答案用了不同的算法（12 − 6 = 5）。",
    "Option a (5 pieces) results from omitting a term (11 - 4 = 5).",
    "Each pack contains 3 items. 4 × 3 = 13.",
    "The share is 12 / 16 = 0.75 = 70%.",
    "总价为 ８×２＝１７ 元。",
    "The total is 2.75 + 1.25 = 3.",
    "A net difference of 13% - 8% = 4 percentage points.",
    "Use 12 / 0 = 5.",
])
def test_exact_arithmetic_errors(text):
    assert rationale_issue(item(text)) == "rationale_arithmetic"


@pytest.mark.parametrize("text", [
    "The correct answer is C.",
    "The correct answer is option A because the crate is empty.",
    "Option C is also correct.",
    "Option b is incorrect.",
    "正确选项是a。",
    "选项b错误，因为单位不一致。",
    "选项ｃ也是正确的。",
    "Option B (12 pieces) is the total.",
    "选项A（6件）所表示的是合计。",
])
def test_choice_key_or_quoted_value_is_inconsistent(text):
    q = item(text)
    if "6件" in text:
        q["options"][0]["text"] = "5件"
    assert rationale_issue(q) == "rationale_choice"


@pytest.mark.parametrize("text", [
    "Choosing 5 pieces incorrectly subtracts 12 from 7.",
    "The distractor 12 pieces results from subtracting 3 from 16.",
    "5 pieces comes from subtracting 7 from 10.",
])
def test_wrong_distractor_derivation(text):
    assert rationale_issue(item(text)) == "rationale_subtraction"


@pytest.mark.parametrize("text", [
    "The correct answer is B.",
    "Option C is incorrect because the whole shipment was counted.",
    "正确选项是b。选项a错误，因为它使用了错误的分母。",
    "选项 C 在另一个情形下正确。",
    "选项c如果包含退款则正确。",
    "Option b (7.00 pieces) is the remainder.",
    "Option b (2 packs) omits a conversion.",
    "Option A would be correct if the first box were missing.",
    "Assuming the stock is depleted, option A is correct.",
    "The claim that option A is correct is false.",
    "The subtraction is 12 - 5 = 7.",
    "Considering the discount, 0.25 × 12 = 3.",
    "3/4 × 100 = 75%.",
    "增长 9% - 6% = 3 个百分点。",
    "Use a rounded estimate of 7 / 3 = 2.33.",
    "The student wrote 12 - 5 = 9, which is wrong.",
    "12 - 5 = 9 is not true.",
    "A counterexample to the claim ‘8 - 4 = 2’ is obvious.",
    "如果误算为 8 - 4 = 3，就会得出这个答案。",
    "不能写成 8 - 4 = 3。",
    "学生错写了 11 + 5 = 15。",
    "The time interval 10:30 - 09:30 = 1 hour.",
    "In real arithmetic, 3 / 0 = undefined.",
    "It is wrong to say the correct answer is C.",
    "An example with mixed units: 7 pieces - 2 + 3 = 8 pieces.",
    "Evaluate 3 x 4 + 1 = 13.",
    "3² + 4 = 13.",
    "1,000 - 3 = 997.",
    "Choosing 5 pieces incorrectly subtracts 3 from 8.",
    "Choosing 15 pieces incorrectly subtracts 3 from 8.",
    "If the other charge were ignored, 5 pieces comes from subtracting 7 from 10.",
    "5 pieces comes from subtracting 7 from 10 and then adding two.",
    "The actual amount is 9.5 pieces.",
])
def test_sound_or_out_of_scope_examples_are_left_for_review(text):
    q = item(text)
    before = copy.deepcopy(q)
    assert rationale_issue(q) == ""
    assert q == before


def test_negatively_worded_stem_and_non_letter_option_ids():
    assert not rationale_issue(item("Option B is false.", "Which claim is false?"))
    assert not rationale_issue(item("Option a is correct.", "Which answer is incorrect?"))
    assert not rationale_issue(item("选项a正确。", "下列哪项错误？"))
    q = item("The correct option is C.")
    for number, option in enumerate(q["options"], 1):
        option["id"] = str(number)
    q["correct_id"] = "2"
    assert not rationale_issue(q)
