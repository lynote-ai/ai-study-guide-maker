"""Only propose a missing verified passage. Leave semantics to the reviewers."""
from copy import deepcopy

import pytest

from app.premises import cite_missing_premise


def ref(quote, locator="page 2", source_name="handout"):
    return dict(quote=quote, locator=locator, source_name=source_name)


NAME = ("本学院只保存本院名册，不含其他学院的记录。", "明灯学院举办典礼。",
        "哪些材料留存？", "名册来自明灯学院。")
QUEUE = ("The queue holds four jobs.", "There are no cancellations and no durations are recorded.",
         "How many jobs remain?", "Two jobs remain in the queue.")
GROUP = ("汇总表只记录各组人数和平均分。", "两组使用同一份试卷，分组互不重叠。",
         "能算合并成绩吗？", "可以推算总平均分。")
AMENDMENT = ("临时到场人数要求不变。", "新规仅将线上预约小组的门槛降到5人。",
             "临时到场可以吗？", "通知仅降低线上预约门槛。")
RECEIPTS = ("Only ten items were paid for.", "The weekly receipts report counts paid items only.",
            "How much revenue was received?", "Multiply the number of paid items by the price.")
CASES = [NAME, QUEUE, GROUP, AMENDMENT, RECEIPTS]


def build(case):
    known, rule, stem, explanation = case
    q = dict(stem=stem, explanation=explanation, evidence=[ref(known)], correct_id="a",
             hint="Review the source.", options=[dict(id="a", text="unchanged")])
    return q, ref(rule)


@pytest.mark.parametrize("case", CASES)
def test_precise_addition_never_changes_the_claim(case):
    q, rule = build(case)
    points = [dict(rule, pid="p1"), *q["evidence"]]
    before = deepcopy((q, points))
    revised = cite_missing_premise(q, points)
    assert revised == {**q, "evidence": [*q["evidence"], rule]}
    assert (q, points) == before
    assert cite_missing_premise(revised, points) == revised


@pytest.mark.parametrize("case", CASES)
def test_no_crossing_boundaries_or_guessing_among_matches(case):
    q, rule = build(case)
    for changes in ({"source_name": "second"}, {"locator": "page 3"},
                    {"quote": "假设" + rule["quote"]}):
        assert cite_missing_premise(q, [*q["evidence"], {**rule, **changes}]) == q
    assert cite_missing_premise(q, [*q["evidence"], rule, rule]) == q


@pytest.mark.parametrize("case,other", [
    (NAME, "远山学院举办典礼。"),
    (NAME, "档案不含明灯学院。"),
    (QUEUE, "The queue has some cancellations."),
    (QUEUE, "The report does not establish that there were no cancellations."),
    (GROUP, "两组使用同一份试卷。"),
    (GROUP, "两组试卷不同，分组互不重叠。"),
    (AMENDMENT, "新规仅将线下预约小组的门槛降到5人。"),
    (AMENDMENT, "新规仅将线上预约小组的门槛提高到9人。"),
    (RECEIPTS, "The sales report includes unpaid items only."),
])
def test_weak_or_opposite_rule(case, other):
    q, _ = build(case)
    assert cite_missing_premise(q, [*q["evidence"], ref(other)]) == q


def test_do_not_merge_institution_and_pronoun_on_separate_pages():
    q, rule = build(NAME)
    q["evidence"].append(ref("报名表。", "page 3"))
    assert cite_missing_premise(q, [*q["evidence"], {**rule, "locator": "page 3"}]) == q
    assert cite_missing_premise(q, [*q["evidence"], rule, ref("竹林学院公布名册。")]) == q


@pytest.mark.parametrize("case,stem,solution", [
    (QUEUE, "Which job is next?", "Use the FIFO queue."),
    (QUEUE, "With no cancellations, how many jobs remain?", "Two jobs remain in the queue."),
    (AMENDMENT, "临时组如何处理？", "临时到场仍按原门槛处理。"),
    (RECEIPTS, "How many orders?", "Revenue uses paid items."),
])
def test_avoid_unnecessary_background(case, stem, solution):
    q, rule = build(case)
    q.update(stem=stem, explanation=solution)
    assert cite_missing_premise(q, [*q["evidence"], rule]) == q
