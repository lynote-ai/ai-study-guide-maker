"""Worked order thresholds must not invent sales or silently change units."""

import pytest

from app.contribution import worked_contribution
from app.revision import _scan


def _points(price=18, cost=6, fixed=60, unit="元"):
    facts = [
        f"每笔已完成订单收取{price}{unit}。",
        f"每笔完成订单消耗{cost}{unit}，取消订单没有收支。",
        f"当天还需支付{fixed}{unit}的固定费用。",
        "记录中没有给出当天接单量或取消量。",
    ]
    return [dict(pid=f"p{i}", source_name="ledger", locator=f"slide {i}", quote=fact)
            for i, fact in enumerate(facts, 1)]


def _body(points, english=False):
    draft = worked_contribution(points, english)
    assert draft
    assert all(set(s["point_ids"]) == {p["pid"] for p in points} for s in draft["steps"])
    assert _scan(draft["steps"], draft["summary_md"], points, english)[1:] == ({}, "")
    return "\n".join(step["text"] for step in draft["steps"])


@pytest.mark.parametrize("english", [False, True])
@pytest.mark.parametrize("price,cost,fixed,unit,expected", [
    (18, 6, 60, "元", "60 ÷ 12 = 5"),
    (23, "三个", 40, "积分", "40 ÷ 20 = 2"),
    (8, 5, 3, "金币", "3 ÷ 3 = 1"),
])
def test_threshold_not_observed_volume(english, price, cost, fixed, unit, expected):
    text = _body(_points(price, cost, fixed, unit)[::-1], english)
    assert expected in text
    assert ("unknown" if english else "无法确定") in text
    assert ("no profit" if english else "没有利润") in text


@pytest.mark.parametrize("fixed", [2, 61])
@pytest.mark.parametrize("english", [True, False])
def test_indivisible_costs_cannot_break_even(fixed, english):
    text = _body(_points(fixed=fixed), english)
    assert ("Round up" if english else "向上取整") in text
    assert ("surplus" if english else "盈余") in text
    assert ("Exact break-even is impossible" if english else "无法做到收支恰好相等") in text
    assert "÷" not in text


@pytest.mark.parametrize("index,fact", [
    (0, "每笔已完成订单最多收取18元。"),
    (0, "每笔已完成订单收取18个积分。"),
    (1, "每笔完成订单消耗6元，取消订单收取手续费。"),
    (1, "每笔完成订单消耗6元，取消订单没有收支。超过十笔另有返利。"),
    (2, "每月需支付60元的固定费用。"),
    (2, "当天还需支付6.5元的固定费用。"),
    (3, "记录中给出当天接单量或取消量。"),
])
def test_partial_or_changed_conditions(index, fact):
    points = _points()
    points[index]["quote"] = fact
    assert worked_contribution(points, False) is None


def test_no_mixed_sources_duplicate_missing_or_nonpositive_margin():
    points = _points()
    for invalid in (None, [None]*4, points[:-1], points + points[:1], points[:3] + points[1:2],
                    _points(cost=18), _points(cost=21), _points(fixed=0)):
        assert worked_contribution(invalid, False) is None
    for patch in ({"source_name": "other"}, {"pid": "p2"}, {"quote": ""}):
        assert worked_contribution([{**points[0], **patch}] + points[1:], False) is None
