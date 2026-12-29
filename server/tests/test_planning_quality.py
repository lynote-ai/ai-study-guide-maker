"""Offline content and grouping checks for the bounded note extractor."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from app import planning
from app.llm import ConfigurationError, LLMError
from app.textutil import locate_quote, note_statements


def span(text, material="m", name="notes.md", number=1):
    return dict(
        text=text, material_name=name, material_id=material,
        id=f"s{number}", locator=f"section {number}",
    )


def extract(monkeypatch, spans, quotes):
    model = AsyncMock(return_value={"points": [{"quote": q} for q in quotes]})
    monkeypatch.setattr(planning, "chat_json", model)
    warnings = []
    points = asyncio.run(planning.extract(None, spans, "Which rule applies?", warnings))
    model.assert_awaited_once()
    for i, point in enumerate(points, 1):
        point["pid"] = f"p{i}"
    return points, warnings


def test_misquoted_measurements_are_recovered_as_exact_statements(monkeypatch):
    lines = [
        "仪表每小时记录一次，单位为升。",
        "第一小时读数为零升，下一次读数为14升。",
        "最后一次没有读数。",
        "仅对已记录的读数求平均。",
    ]
    spans = [span("# 仪表报告\n\n" + "\n\n".join(lines))]
    points, warnings = extract(monkeypatch, spans, ["最后一次读数为零升。"])
    assert [p["quote"] for p in points] == lines
    assert all(locate_quote(p["quote"], spans) is spans[0] for p in points)
    assert warnings and "source check" in warnings[0]


def test_missing_exception_and_condition_stay_with_rule(monkeypatch):
    lines = [
        "The gate opens at 06:30.",
        "Visitors pay 1.75 credits per trip.",
        "Entry is free if the bus is late.",
    ]
    points, warnings = extract(monkeypatch, [span(" ".join(lines))], lines[:1])
    assert [p["quote"] for p in points] == lines
    outline = dict(
        title="Entry rules",
        chapters=[dict(point_ids=["p3"]), dict(point_ids=["p2", "p1"])],
    )
    [chapter] = planning.cover(outline, points, warnings)
    assert chapter["points"] == points
    assert not warnings
    [chapter] = planning.cover({}, points, warnings)
    assert chapter["points"] == points
    assert "incomplete" in warnings[0]


def test_revision_across_files_keeps_distinct_evidence(monkeypatch):
    first = "Walk-in groups need eight members."
    old = span(first + "\n\nThe rule applies to bookings too.", name="old.txt")
    new = span(first + "\n\nBookings now require four people.", "n", "new.txt", 2)
    points, _ = extract(monkeypatch, [old, new], [first])
    assert [(p["source_name"], p["locator"]) for p in points if p["quote"] == first] == [
        ("old.txt", "section 1"), ("new.txt", "section 2")
    ]
    [chapter] = planning.cover({"chapters": []}, points)
    assert len(chapter["points"]) == 4


def test_dependent_qualifiers_and_dialogue_keep_their_context():
    lines = [
        "The second peak was at 0.32 seconds. The first was at 0.12 seconds.",
        "The sound arrived from the same direction.",
    ]
    assert note_statements("\n".join(lines)) == lines
    assert note_statements("小吴说：“车已经走了。”老师说：“不一定。”") == [
        "小吴说：“车已经走了。”老师说：“不一定。”"
    ]
    assert note_statements("水深读数为4.25米。最晚在15:30测量。") == [
        "水深读数为4.25米。", "最晚在15:30测量。"
    ]


def test_pdf_soft_wrap_does_not_splice_across_pages(monkeypatch):
    spans = [
        span("The mean uses only valid\nreadings.", name="gauge.pdf"),
        span("Missing readings are never zero.", name="gauge.pdf", number=2),
    ]
    points, _ = extract(monkeypatch, spans, [])
    assert [(p["quote"], p["locator"]) for p in points] == [
        ("The mean uses only valid readings.", "section 1"),
        ("Missing readings are never zero.", "section 2"),
    ]


@pytest.mark.parametrize("text", [
    "Time | Price\n07:45 | 12\nWhat is the rate?",
    "A caption without a stop\nSome slides have no captions.",
    "07:25.\n09:25.",
    "\n".join(f"Entry {i} is valid." for i in range(13)),
    "A line is valid.\n\n" + "long " * 350 + "end.",
])
def test_ineligible_material_does_not_force_all_lines(text):
    assert not planning._short_note([span(text)], [])


@pytest.mark.parametrize("exc", [ConfigurationError("config"), LLMError("unavailable")])
def test_model_errors_do_not_turn_into_apparent_success(monkeypatch, exc):
    monkeypatch.setattr(planning, "chat_json", AsyncMock(side_effect=exc))
    with pytest.raises(type(exc)):
        asyncio.run(planning.extract(None, [span("The main gate opens at noon. Entry is free.")]))

