"""Regression tests for bounded, independently checked practice-only repairs."""
import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app import practice, teaching, writing
from app.llm import ConfigurationError, LLMError


POINTS = [
    dict(pid=f"p{i}", source_name="Packing.md", locator=str(i), quote=s)
    for i, s in enumerate((
        "Each box holds 15 packs.", "A carton holds 3 boxes.",
        "A shipment holds 5 cartons.", "Only sealed boxes are counted.",
    ), 1)
]
COURSE = {"title": "Order", "goal": "Work out pack counts.", "guide_language": "en"}


def chapter():
    return dict(title="Packing", overview="Understand counts.", points=POINTS)


def q(stem="How many boxes fit per carton?", *, kind="recall"):
    return dict(stem=stem, kind=kind, point_ids=["p2"],
                options=[dict(id="a", text="3"), dict(id="b", text="6"), dict(id="c", text="1")],
                correct_id="a", hint="Pay attention to units.",
                explanation="One carton takes three boxes.")


def step(items, text="Start with boxes and then count cartons."):
    return dict(steps=[dict(text=text, point_ids=[p["pid"] for p in POINTS])],
                summary_md="Check the packing unit.", questions=items)


def verdict(*ratings, lesson=True, idx=1):
    return dict(goal_gaps=[], overview_ok=True, chapters=[
        dict(index=idx, lesson_ok=lesson, questions=[
            dict(index=n, supported=kind is not None, application=kind == "apply")
            for n, kind in enumerate(ratings, 1)
        ])])


def solved(*matches):
    return dict(answers=[dict(index=i, matches=a, point_ids=["p2"]) for i, a in enumerate(matches, 1)])


def transfer():
    return dict(q("How many boxes fill two cartons?", kind="application"),
                correct_id="b", explanation="Each of two cartons fits three boxes.")


def run(monkeypatch, drafts, reviews, repairs, solves):
    main = AsyncMock(side_effect=[*drafts, *reviews])
    repair = AsyncMock(side_effect=repairs)
    solve = AsyncMock(side_effect=solves)
    monkeypatch.setattr(writing, "chat_json", main)
    monkeypatch.setattr(practice, "chat_json", repair)
    monkeypatch.setattr(teaching, "chat_json", solve)
    ch = chapter()
    draft = asyncio.run(writing.lesson(None, COURSE, ch))
    ds = [draft]
    plan = {"title": "Packing", "overview": "Pack the cartons."}
    quality = dict(warnings=[], degraded_chapters=[])
    asyncio.run(writing.review(None, COURSE, plan, [ch], ds, quality))
    return ds[0], quality, main, repair, solve


@pytest.mark.parametrize("n,expected", [(1,2), (3,2), (4,3), (5,3), (6,4), (12,4), (40,4)])
def test_dynamic_target(n, expected):
    ch = dict(chapter(), points=([*POINTS] * 10)[:n])
    assert json.loads(writing.lesson_message(COURSE, ch))["practice_target"] == expected


@pytest.mark.parametrize("a,b", [("50%", "0.5"), ("3/4", "75%"), ("4个", "４.0个"),
                                 ("0", "−0.00"), ("3 cm", "3.00 cm")])
def test_equivalent_key_is_blocked(a, b):
    item = q()
    item["options"][0]["text"], item["options"][1]["text"] = a, b
    assert not practice.candidates({"questions": [item]}, POINTS, False)


@pytest.mark.parametrize("a,b", [("3 m", "3 cm"), ("3%", "3"), ("x!", "x"), ("1/0", "0")])
def test_different_units_or_symbolic_choices_need_review(a, b):
    item = q()
    item["options"][0]["text"], item["options"][1]["text"] = a, b
    assert not practice.ambiguous_choice(item)


def test_upstream_premise_repaired_before_review_and_not_inferred_from_scenario():
    item = dict(q(), explanation="Do not use 15 packs, the capacity of a box.")
    [candidate] = practice.candidates({"questions": [item]}, POINTS, True)
    assert [p["locator"] for p in candidate["evidence"]] == ["2", "1"]
    item["stem"] = "If you have 15 packs, how many boxes per carton?"
    [candidate] = practice.candidates({"questions": [item]}, POINTS, True)
    assert len(candidate["evidence"]) == 1
    item["stem"] = "How many boxes per carton?"
    duplicate = dict(POINTS[0], pid="p5", quote="A label costs 15 credits.")
    [candidate] = practice.candidates({"questions": [item]}, POINTS + [duplicate], True)
    assert [p["locator"] for p in candidate["evidence"]] == ["2", "1"]
    duplicate = dict(duplicate, quote="A shelf has 15 packs.")
    [candidate] = practice.candidates({"questions": [item]}, POINTS + [duplicate], True)
    assert len(candidate["evidence"]) == 1


def test_amount_does_not_restore_wrong_unit_or_force_a_format_choice():
    item = dict(q(), explanation="The fee is 15 credits.")
    [candidate] = practice.candidates({"questions": [item]}, POINTS, True)
    assert len(candidate["evidence"]) == 1
    item = q("How do you write half as a decimal?")
    item["options"][0]["text"], item["options"][1]["text"] = "0.5", "50%"
    assert not practice.ambiguous_choice(item)


def test_one_refill_preserves_lesson_and_both_reviews_are_required(monkeypatch):
    row, stats, main, repair, solve = run(monkeypatch,
        [step([q(), q("Rejected item?")])],
        [verdict("recall", None), verdict("apply")],
        [{"questions": [q("Rejected item."), q(), transfer()]}],
        [solved(["a"]), solved(["b"])])
    assert len(row["questions"]) == 2 and row["questions"][1]["kind"] == "application"
    assert row["lesson_md"].startswith("Start with boxes") and not stats["warnings"]
    assert repair.await_count == 1 and main.await_count == 3 and solve.await_count == 2
    payload = json.loads(repair.call_args.args[2])
    assert payload["count"] == 2 and payload["language"] == "English"
    assert "Rejected item?" in payload["avoid"]
    assert "correct_id" not in repair.call_args.args[2] and "lesson" not in payload
    assert all("correct_id" not in c.args[2] and "explanation" not in c.args[2] for c in solve.call_args_list)
    assert stats["practice_checks"][0]["kept"] == 2


@pytest.mark.parametrize("bad_review", [{}, verdict(None), verdict("apply", lesson=False), LLMError("offline")])
def test_no_new_keys_if_refill_review_fails(monkeypatch, bad_review):
    row, stats, _, repair, solve = run(monkeypatch, [step([q()])],
        [verdict("recall"), bad_review], [{"questions": [transfer()]}], [solved(["a"])])
    assert len(row["questions"]) == 1 and stats["warnings"]
    assert repair.await_count == solve.await_count == 1


@pytest.mark.parametrize("bad_answer", [solved(["a", "b"]), solved(["c"]), {}, LLMError("offline")])
def test_failed_new_solver_preserves_first_question(monkeypatch, bad_answer):
    row, stats, _, repair, solve = run(monkeypatch, [step([q()])],
        [verdict("recall"), verdict("apply")], [{"questions": [transfer()]}], [solved(["a"]), bad_answer])
    assert [x["stem"] for x in row["questions"]] == [q()["stem"]]
    assert stats["warnings"] and repair.await_count == 1 and solve.await_count == 2


def test_repair_outage_is_local(monkeypatch):
    row, stats, _, repair, solve = run(monkeypatch, [step([q()])],
        [verdict("recall")], [LLMError("private")], [solved(["a"])])
    assert len(row["questions"]) == 1 and repair.await_count == solve.await_count == 1
    assert "private" not in str(stats) and stats["warnings"]


def test_configuration_error_stops_job(monkeypatch):
    with pytest.raises(ConfigurationError):
        run(monkeypatch, [step([])], [verdict()], [ConfigurationError("invalid")], [])


@pytest.mark.parametrize("bad_answer", [{}, LLMError("offline")])
def test_initial_interruption_never_invokes_repair(monkeypatch, bad_answer):
    row, stats, _, repair, _ = run(monkeypatch, [step([q()])],
        [verdict("recall")], [], [bad_answer])
    assert not row["questions"] and stats["warnings"] and not repair.await_count


def test_no_retry_for_a_malformed_review(monkeypatch):
    row, stats, _, repair, solve = run(monkeypatch, [step([q()])], [verdict()], [], [])
    assert not row["questions"] and stats["warnings"]
    assert not repair.await_count and not solve.await_count


def test_a_rejected_lesson_never_appears_in_source_review(monkeypatch):
    row, stats, main, repair, solve = run(monkeypatch, [step([q(), transfer()], "Rejected content.")],
        [verdict(None, "apply", lesson=False), verdict("apply")], [], [solved(["b"])])
    assert len(row["questions"]) == 1 and row["source_practice"] and stats["warnings"]
    assert row["questions"][0]["stem"] == transfer()["stem"]
    assert "Rejected content" not in str(row) + main.call_args.args[2]
    assert not repair.await_count and solve.await_count == 1


def test_numerical_retry_can_reuse_a_sound_exercise(monkeypatch):
    row, stats, _, repair, _ = run(monkeypatch,
        [step([transfer()], "It takes 999 boxes."), step([q()])],
        [verdict("recall", "apply")], [{"questions": []}], [solved(["a"], ["b"])])
    assert len(row["questions"]) == 2 and "999" not in str(row)
    assert not stats["warnings"] and repair.await_count == 1


def test_when_full_replace_one_recall_only_with_verified_transfer():
    pool = [q("One?"), q("Two?"), q("Three?")]
    assert practice.shortfall(pool, 3) == 1
    assert practice.combine(pool, [q("Fourth?")], 3) == pool
    improved = practice.combine(pool, [transfer()], 3)
    assert len(improved) == 3 and improved[-1] == transfer()
    assert practice.shortfall(improved, 3) == 0


@pytest.mark.parametrize("overview_ok,conflict", [(True, False), (False, False), (True, True)])
def test_split_reviews_get_one_global_overview_check(monkeypatch, overview_ok, conflict):
    chapters = [chapter() for _ in range(4)]
    quiz = practice.candidates({"questions": [q(), transfer(), q("Other check?")]}, POINTS, True)
    drafts = [{**writing._excerpt(ch), "excerpt_only": False, "questions": quiz} for ch in chapters]
    groups = list(writing._review_groups(chapters, drafts))
    assert len(groups) == 2
    reviews = [dict(overview_ok=False, chapters=[
        verdict("recall", "apply", "recall", idx=c["index"])["chapters"][0] for c in g
    ]) for g in groups]
    reviews.append(dict(overview_ok=overview_ok, goal_gaps=[], chapters=[
        verdict(idx=i, lesson=not (conflict and i == 3))["chapters"][0] for i in range(1, 5)
    ]))
    model = AsyncMock(side_effect=reviews)
    monkeypatch.setattr(writing, "chat_json", model)
    monkeypatch.setattr(teaching, "chat_json", AsyncMock(return_value=solved(["a"], ["b"], ["a"])))
    plan = dict(title="Packing", overview="All four.")
    quality = dict(warnings=[], degraded_chapters=[])
    asyncio.run(writing.review(None, COURSE, plan, chapters, drafts, quality))
    payload = json.loads(model.call_args.args[2])
    assert len(payload["chapters"]) == 4 and not any(c["questions"] for c in payload["chapters"])
    assert payload["goal_complete_context"] and model.await_count == 3
    publish = overview_ok and not conflict
    assert bool(plan["overview"]) == publish and bool(quality["warnings"]) != publish
    if conflict:
        assert drafts[2]["excerpt_only"] and not drafts[2]["questions"]
        assert quality["degraded_chapters"] == [3]
        assert quality["practice_checks"][2]["kept"] == 0


def test_no_practice_in_two_invalid_numeric_drafts_gets_a_single_source_only_retry(monkeypatch):
    bad = step([], "There are 999 packs.")
    row, stats, main, repair, solve = run(monkeypatch, [bad, bad], [verdict("apply")],
        [{"questions": [transfer()]}], [solved(["b"])])
    assert repair.await_count == solve.await_count == 1
    assert "999" not in str(row) + repair.call_args.args[2] + main.call_args.args[2]
    assert row["source_practice"] and row["questions"] and stats["degraded_chapters"] == [1]
