"""Scoped-repair regression tests, no outbound calls."""
import asyncio
from copy import deepcopy
import json
from unittest.mock import AsyncMock

import pytest

from app import practice, revision, teaching, writing
from app.llm import ConfigurationError, LLMError
from app.validation import validate_lesson

POINTS = [dict(pid=f"p{i}", quote=t, source_name="private.md", locator=f"§{i}") for i, t in enumerate(
    ("A tray holds 12 cards.", "There are 3 trays.", "Each card needs 2 stamps."), 1)]
S1 = "Use the tray as the unit.\nEach tray has 12 cards."
S2 = "Total cards: 12 × 3 = 36."
S3 = "Each card requires 2 stamps."
SUMMARY = "Multiply the capacity by the number of trays."
COURSE = dict(title="Test", goal="Count cards", guide_language="en")


def first(text="Bad calculation: 12 × 3 = 999.", summary="There are 999 cards."):
    return dict(steps=[dict(text=t, point_ids=[f"p{i}"])
                       for i, t in enumerate((S1, text, S3), 1)], summary_md=summary, questions=[])


def fix(text=S2, **extra):
    return dict(updates=[dict(index=2, text=text)], summary_md=SUMMARY, **extra)


def call(monkeypatch, raw, updates):
    mock = AsyncMock(side_effect=[deepcopy(raw), updates])
    monkeypatch.setattr(writing, "chat_json", mock)
    ch = dict(title="Card order", overview="Count cards", points=POINTS)
    result = asyncio.run(writing.lesson(None, COURSE, ch))
    assert mock.await_count == 2 and mock.call_args.args[1] == revision.REVISION_SYSTEM
    payload = json.loads(mock.call_args.args[2])
    assert "999" not in str(result) + str(payload)
    assert [p["quote"] for p in result["citations"]] == [p["quote"] for p in POINTS]
    return result, payload, ch


def test_preserve_good_steps_in_place_and_recheck(monkeypatch):
    row, data, _ = call(monkeypatch, first(), fix())
    assert not row["partial_lesson"] and row["summary_md"] == SUMMARY
    assert row["lesson_md"] == teaching.assemble(first(S2)["steps"], POINTS)
    assert row["revision"]["restored"] == [2] and not row["revision"]["remaining"]
    assert data["repair"][0]["index"] == 2
    assert [s["text"] for s in data["kept"]] == [S1, S3]
    assert "questions" not in data
    assert not validate_lesson(row["lesson_md"], row["summary_md"], POINTS)
    assert row["diagnostics"][0]["line"] == 6


def test_only_the_summary_needs_repair(monkeypatch):
    row, data, _ = call(monkeypatch, first(S2), {"updates": [], "summary_md": SUMMARY})
    assert not data["repair"] and len(data["kept"]) == 3
    assert row["revision"]["summary_issue"] and row["revision"]["complete"]
    assert row["lesson_md"] == teaching.assemble(first(S2)["steps"], POINTS)


@pytest.mark.parametrize("replacement", [
    {}, {"updates": [], "summary_md": SUMMARY},
    fix("Unrelated: 501 cards."), fix("> fake quote"), fix("A penalty applies."),
    fix("换成中文。"), fix(""), fix(11), fix("Forged", steps=[]), fix("Forged", questions=[]),
    dict(updates=[dict(index=True, text="Forged")], summary_md=SUMMARY),
    dict(updates=[dict(index=1, text="Forged")], summary_md=SUMMARY),
    dict(updates=[dict(index=2, text="Forged", point_ids=["p1"])], summary_md=SUMMARY),
    dict(updates=[dict(index=2, text="Forged")]*2, summary_md=SUMMARY),
    LLMError("provider details"),
])
def test_repair_cannot_change_a_valid_step_or_inject_metadata(monkeypatch, replacement):
    row, data, _ = call(monkeypatch, first(), replacement)
    assert row["partial_lesson"] and not row["summary_md"]
    assert row["revision"]["remaining"] == [2]
    assert S1 in row["lesson_md"] and S3 in row["lesson_md"]
    assert all(row["lesson_md"].count("> "+p["quote"]) == 1 for p in POINTS)
    assert not any(t in str(row) for t in ["Forged", "501", "provider details", "penalty", "换成中文", "fake quote"])


def test_bad_summary_never_revokes_repaired_prose(monkeypatch):
    row, _, _ = call(monkeypatch, first(), dict(fix(), summary_md="A total of 502."))
    assert row["partial_lesson"] and not row["summary_md"] and S2 in row["lesson_md"]
    assert "502" not in str(row)


def test_later_step_depending_on_withheld_work_must_be_repaired(monkeypatch):
    raw = first("12 × 3 = 36.\nUnsupported: 999.")
    raw["steps"][2]["text"] = "36 × 2 = 72 stamps."
    row, payload, _ = call(monkeypatch, raw, {})
    assert [s["index"] for s in payload["repair"]] == [2, 3]
    assert "36" not in row["lesson_md"] and "72" not in row["lesson_md"]


def test_repair_with_wrong_index_cannot_reintroduce_dropped_dependencies(monkeypatch):
    raw = first("12 × 3 = 36.\nUnsupported: 999.")
    raw["steps"][2]["text"] = "36 × 2 = 72 stamps."
    row, _, _ = call(monkeypatch, raw, dict(updates=[
        dict(index=2, text="Count the trays."), dict(index=3, text="36 × 2 = 72 stamps.")
    ], summary_md=SUMMARY))
    assert row["partial_lesson"] and row["revision"]["restored"] == [2]
    assert row["revision"]["remaining"] == [3] and "72" not in row["lesson_md"]


def test_configuration_failure_does_not_localize(monkeypatch):
    with pytest.raises(ConfigurationError):
        call(monkeypatch, first(), ConfigurationError("invalid"))


@pytest.mark.parametrize("ok", [True, False])
def test_retained_steps_require_review_and_never_become_complete(monkeypatch, ok):
    row, _, ch = call(monkeypatch, first(), LLMError("disabled"))
    reviewer = AsyncMock(return_value=dict(overview_ok=True,goal_gaps=[],
        chapters=[dict(index=1,lesson_ok=ok,questions=[])]))
    monkeypatch.setattr(writing, "chat_json", reviewer)
    stats = dict(warnings=[],degraded_chapters=[])
    plan = dict(title="Trays", overview="Unverified plan")
    ds = [row]
    asyncio.run(writing.review(None, COURSE, plan, [ch], ds, stats))
    assert json.loads(reviewer.call_args.args[2])["chapters"][0]["partial_lesson"]
    assert (S1 in ds[0]["lesson_md"]) == ok
    assert stats["degraded_chapters"] == [1] and not plan["overview"]
    assert "private.md" not in str(stats) and "999" not in str(stats)
    assert stats["draft_checks"][0]["revision"]["remaining"] == [2]


@pytest.mark.parametrize("key", ["unique_ok", "evidence_ok", "explanation_ok"])
def test_generic_approval_cannot_override_explicit_failure(key):
    check = dict(supported=True, application=True)
    for bad in (False, 1, "true", None):
        check[key] = bad
        assert not writing._approved_question({}, check, 1, {})


def test_clear_calendar_context_is_distinct_from_a_quantity():
    q = dict(stem="Which date is correct?", explanation="The bridge opened in 1778.",
             evidence=[dict(quote="A different date is listed.")])
    date = dict(quote="The public opening of the bridge was in 1778.", source_name="date",locator="1")
    amount = dict(quote="The retired office recorded 1778 units.", source_name="amount",locator="2")
    assert practice.supply_premises(q,[date,amount])["evidence"] == [*q["evidence"],date]


def test_local_wrong_equation_is_removed_before_key_review():
    item = dict(stem="What is the size of a tray?", hint="Check a single tray.",
                explanation="The result is 12. Also 50 - 5 = 35.",
                point_ids=["p1"], correct_id="a", kind="recall",
                options=[dict(id="a",text="12"),dict(id="b",text="15")])
    assert not practice.candidates({"questions":[item]},POINTS,True)
    item["explanation"]="The stated capacity is 12."
    assert practice.candidates({"questions":[item]},POINTS,True)


@pytest.mark.parametrize("stem,answer,blocked", [
    ("The booking begins at 12:15 and must end by 15:00. What is the cost?", "20 credits", True),
    ("A visit starts at 11:00. What is the total fee?", "9", True),
    ("11:00开始借用，最晚14:00之前还，应付多少钱？", "6元", True),
    ("The booking starts at 10:15 and ends at 12:30. What is the cost?", "20 credits", False),
    ("A booking starts at 10:15 for two hours. What is the cost?", "20 credits", False),
    ("A rental starts at 10:15. What is the maximum fee?", "20 credits", False),
    ("A slot starts at 11:30. What is the cost?", "It depends on duration.", False),
    ("A slot starts at 11:30. What is the cost?", "0 credits", False),
    ("11:00开始借用，12:30归还，应付多少钱？", "6元", False),
])
def test_unsupported_elapsed_time(stem, answer, blocked):
    from app.rationale import rationale_issue
    q = dict(stem=stem, correct_id="a", explanation="Check the hourly price.",
             options=[{"id":"a","text":answer},{"id":"b","text":"Other"}],
             evidence=[dict(quote="The first hour is free. Each subsequent hour costs 5 credits. The studio closes at 15:00.")])
    assert (rationale_issue(q) == "missing_duration") == blocked
    q["evidence"].append(dict(quote="Every session lasts exactly two hours."))
    assert not rationale_issue(q)


def test_hint_is_a_claim_too():
    item = dict(stem="What is the size of a tray?", hint="Remember the late fee.",
                explanation="Use the stated capacity.", point_ids=["p1"], correct_id="a",
                options=[dict(id="a",text="12"),dict(id="b",text="15")])
    assert not practice.candidates({"questions":[item]},POINTS,True)


def test_half_a_detailed_review_is_not_approval():
    check = dict(supported=True, application=True, evidence_ok=True)
    assert not writing._approved_question({}, check, 1, {})


def test_language_neutral_equation_is_kept_next_to_english(monkeypatch):
    raw = first("12 × 3 = 36")
    row, data, _ = call(monkeypatch, raw, {"updates": [], "summary_md": SUMMARY})
    assert data["repair"] == [] and not row["partial_lesson"]
    assert "12 × 3 = 36" in row["lesson_md"]
