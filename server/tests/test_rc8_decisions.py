"""Offline contracts for the boundary between known quantities and conclusions."""
import asyncio
from unittest.mock import AsyncMock

import pytest

from app import feedback, premises, reasoning_scope, revision
from app.contribution import worked_contribution
from app.rationale import _rounded_equality
from app.validation import validate_lesson


def points(*items):
    return [dict(pid=f"p{i}", source_name="course.txt", locator="s1", quote=item)
            for i, item in enumerate(items, 1)]


@pytest.mark.parametrize("claim,valid", [
    ("82% - 75% = +7 percentage points.", True),
    ("82 percent minus 75 percent equals 7 percentage points.", True),
    ("82% - 75% = +8 percentage points.", False),
    ("82% - 75% = ++7 percentage points.", False),
    ("82% - 75% = +7.", False),
    ("75% - 82% = +7 percentage points.", False),
    ("82% - 75% = +7%. The cost is 7.", False),
    ("82 percent minus 75 equals 7 percent.", False),
    ("82% - 75% = +7%. 7% + 75% = 82%.", True),
])
def test_signed_values(claim, valid):
    src = "The measurements were 75% and 82%."
    assert bool(validate_lesson(claim + "\n> " + src, "Compare the two rates.", points(src))) != valid


def test_tag_list_requires_real_ids_and_deduplicates():
    data = points("First.", "Second.", "Third.")
    q = {"explanation": "需要核对（p1、p2，p3）。", "evidence": []}
    done = feedback.cite_explicit_refs(q, data)
    assert [p["quote"] for p in done["evidence"]] == ["First.", "Second.", "Third."]
    assert feedback.cite_explicit_refs(done, data) == done
    assert feedback.cite_explicit_refs(q, data[:2]) == q
    assert feedback.cite_explicit_refs(q, data + [data[0]]) == q


def test_conditional_rule_or_other_chapter_is_not_a_reference():
    data = points("Old rate: 50%.", "A relative change uses the original rate as its denominator.")
    q = dict(stem="Find the change.", explanation="The relative change is 10%.",
             evidence=[{k:v for k,v in data[0].items() if k != "pid"}])
    assert len(premises.cite_missing_premise(q, data)["evidence"]) == 2
    data[1]["locator"] = "elsewhere"
    assert premises.cite_missing_premise(q, data) == q
    data[1].update(locator="s1", quote="If a relative change uses the old rate as its denominator.")
    assert premises.cite_missing_premise(q, data) == q


def test_available_room_requires_opening_information():
    source = "Both rooms close at 17:00. No opening times are given."
    ask = "Which rooms are available at 12:15?"
    check = reasoning_scope._missing_opening
    assert check(ask, "Both", source, "Both are available then.")
    assert not check(ask, "Unknown", source, "It is unclear whether both are available then.")
    assert not check("Assume both are already open. " + ask, "Both", source, "Both are available then.")
    assert not check("Which closing rule applies?", "Both", source, "Both close at 17:00.")


def test_explicit_population_and_missing_group():
    source = "Six attendees passed. No results for nonattendees."
    stem = "What fraction of all participants (all respondents) passed?"
    assert reasoning_scope._subset_total(stem, "40%", source)
    assert not reasoning_scope._subset_total(stem, "Unknown", source)
    assert not reasoning_scope._subset_total(stem.replace("passed", "attended and passed"), "40%", source)
    assert not reasoning_scope._subset_total(stem.replace("respondents", "attendees"), "40%", source)
    assert not reasoning_scope._subset_total("What is the minimum? " + stem, "40%", source)


@pytest.mark.parametrize("unit", ["积分", "个积分", "元", ""])
def test_threshold_and_exact_equality(unit):
    text = f"固定费用50{unit}除以8约等于6.25，订单数向上取整。"
    assert _rounded_equality("收支相抵需要几单？", "7单", text)
    assert not _rounded_equality("至少几单不亏？", "7单", text)
    assert not _rounded_equality("收支相抵需要几单？", "7单", "固定费用56元除以8等于7。")


def test_missing_real_count_cannot_erase_a_computable_threshold():
    data = points("每笔已完成订单收取18元。", "每笔完成订单消耗6元，取消订单没有收支。",
                  "当天还需支付60元的固定费用。", "记录中没有给出当天接单量或取消量。")
    draft = {"summary_md": "对比实际完成量。", "steps": [
        {"text": "每笔完成订单收入18元，消耗6元。", "point_ids": ["p1", "p2"]},
        {"text": "因此无法计算收支相抵所需的单量。", "point_ids": ["p3", "p4"]}]}
    request = AsyncMock()
    result = asyncio.run(revision.repair_sections(None, {}, data, draft, request))
    assert result["revision"]["recomputed_example"]
    assert "60 ÷ 12 = 5" in result["lesson_md"]
    assert "无法确定当天的实际盈亏" in result["lesson_md"]
    request.assert_not_called()
    data[-1]["material_id"] = "another"
    assert worked_contribution(data, False) is None


def test_readings_are_not_averages_or_integrals():
    source = "监测站每小时记录一次读数，第一个时点为零。"
    assert reasoning_scope.claim_issue("表示该小时内没有水量通过。", source) == "instant_as_interval"
    for ok in ["不表示该小时内没有水量通过。", "只表示该时点的读数为零。", "该小时内是否一直为零尚不清楚。"]:
        assert not reasoning_scope.claim_issue(ok, source)
    assert not reasoning_scope.claim_issue("表示该小时内没有水量通过。", source + "记录的是累计用量。")
