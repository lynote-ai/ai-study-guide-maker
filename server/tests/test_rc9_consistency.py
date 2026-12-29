"""Local regressions for contradictions between a worked step and its conclusion."""
import asyncio
from unittest.mock import AsyncMock

import pytest

from app import feedback, practice, reasoning_scope, revision


def facts(*values):
    return [dict(pid=f"p{i}", source_name="sheet", locator="notes", quote=q)
            for i, q in enumerate(values, 1)]


@pytest.mark.parametrize("line,expected", [
    ("长度为12 - 3 = 9。", True),
    ("长度为12 - 3 + 1 = 10。", False),
    ("The length is 12 − 3 = 9.", True),
    ("The length is 12 − 3 + 1 = 10.", False),
    ("长度为12 - 3 = 10。", True),
    ("如果漏掉端点，长度为12 - 3 = 9。", False),
    ("距离为12 - 3 = 9。", False),
    ("The length is 12 − 3 = 9. Add one for the included endpoint.", False),
    ("The length is 12 − 3 = 9 cm.", False),
])
def test_compare_the_final_length_not_intermediate_numbers(line, expected):
    q = dict(stem="求数组片段长度。", correct_id="key", explanation=line,
             options=[dict(id="key", text="10"), dict(id="alt", text="9")])
    assert feedback.inconsistent_conclusion(q) is expected


def test_recompute_only_the_supported_contribution_model():
    pts = facts("每笔已完成订单收取19元。", "每笔完成订单消耗5元，取消订单没有收支。",
                "当天还需支付42元的固定费用。", "记录中没有给出当天接单量或取消量。")
    draft = {"steps": [{"text": "先计算净贡献，再检查固定费用。", "point_ids": [p["pid"] for p in pts]}],
             "summary_md": "计算收支相抵的订单量，用每笔净贡献除以固定费用。"}
    send = AsyncMock()
    result = asyncio.run(revision.repair_sections(None, {}, pts, draft, send))
    send.assert_not_called()
    assert "42 ÷ 14 = 3" in result["lesson_md"]
    assert not result["partial_lesson"] and result["revision"]["recomputed_example"]
    assert "固定费用除以" in result["summary_md"]
    assert not revision.verified_example(pts[:-1], False, {}, "threshold_confusion")
    assert not revision.verified_example(pts, False, {}, "untrusted_format")


def test_instant_and_interval_are_distinct():
    data = "仪器在各时点记录读数。"
    assert reasoning_scope.claim_issue("表示该小时水量为零，并非故障。", data)
    assert not reasoning_scope.claim_issue("不能据此说明该小时水量为零。", data)
    assert not reasoning_scope.claim_issue("表示该小时水量为零。", data + "读数是累计总量。")


def test_keep_the_scope_of_an_unspecified_rule():
    pts = facts("未说明收费方式。")
    assert reasoning_scope.lesson_issue("收费规则仍按原有规定处理。", pts) == "unstated_fee_continuation"
    assert not reasoning_scope.lesson_issue("不能断言收费规则仍按原有规定处理。", pts)
    assert not reasoning_scope.lesson_issue("收费规则仍按原有规定处理。", pts + facts("收费标准不变。"))
    assert reasoning_scope.claim_issue("不能计算包含返工成本的合格率。", "不合格件，未披露返工费用。")
    assert not reasoning_scope.claim_issue("无法计算返工成本。", "不合格件，未披露返工费用。")


def test_hint_must_not_impose_a_false_choice():
    q = dict(stem="旅客当天支付多少？", correct_id="key", options=[dict(id="key", text="旧价")],
             hint="日期是在公告日之后还是执行日之前？", explanation="执行前沿用旧价。")
    assert "还是" not in practice._method(q)
    assert "旧价" not in practice._method(q)


def test_unknown_outcome_in_a_different_sentence_does_not_qualify_a_ratio():
    source = facts("A survey had 100 respondents.", "40 attendees joined.")
    claim = "Any calculation about attendees uses 40 as the denominator."
    assert reasoning_scope.lesson_issue(claim + " We do not know whether others passed.", source)
    assert not reasoning_scope.lesson_issue("It is not true that " + claim, source)


@pytest.mark.parametrize("text,invalid", [
    ("例子为 18 ÷ 6 = 3。结果精确到整数，因为计算中所有数字都是整数。", True),
    ("例子为 18 ÷ 6 = 3。结果为整数，因为被除数和除数都是整数且能整除。", False),
    ("不能说商一定是整数，因为被除数和除数都是整数。", False),
    ("18 ÷ 6 = 3。商为整数，因为没有余数。", False),
])
def test_integer_inputs_do_not_guarantee_integer_mean(text, invalid):
    assert bool(reasoning_scope.lesson_issue(text, facts("求平均分。"))) is invalid


def test_cited_threshold_keeps_a_supported_decision_without_the_log_inference():
    from app.record_scope import focus_score_proof
    notes = facts("The next task requires at least 9 terms on the free recall test out of 12 possible terms.",
                  "The workshop log contains scores from the study day only.")
    q = dict(stem="A learner scored 10 on the free recall test on the study day. Does the learner qualify?",
             options=[dict(id="a", text="Yes.")], correct_id="a", evidence=notes, hint="Study day?",
             explanation="The score is 10, which is above 9. The workshop log contains scores from the study day only, so this score is valid. Therefore, the learner qualifies.")
    new = focus_score_proof(q)
    assert "workshop log" not in new["explanation"] and "above 9" in new["explanation"]
    assert "log" in q["explanation"]
    for change in [dict(evidence=notes[:1]), dict(evidence=notes[1:]),
                   dict(stem=q["stem"].replace("10", "7")), dict(stem=q["stem"].replace("10", "15")),
                   dict(stem=q["stem"].replace("free recall", "recognition"))]:
        other = {**q, **change}
        assert focus_score_proof(other) is other
