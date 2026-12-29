"""A successful repair needs a verified application, not a writer label."""
import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app import practice, teaching, writing
from app.llm import LLMError


def item(stem, kind="recall"):
    return dict(stem=stem, kind=kind, point_ids=["p1"], hint="Check how many books are in one box.",
                explanation="There are three books per box.",
                options=[dict(id=k, text=v) for k, v in zip("abc", ["3", "6", "8"])], correct_id="a")


def verdict(*apply):
    return dict(index=1, lesson_ok=True, questions=[
        dict(index=i, supported=True, application=v, unique_ok=True, evidence_ok=True, explanation_ok=True)
        for i, v in enumerate(apply, 1)])


def solution(n):
    return dict(answers=[dict(index=i, matches=["a"], option_checks=["fits","out","out"], point_ids=["p1"])
                         for i in range(1, n + 1)])


def run(monkeypatch, *, ratings=(False, True), result=None, n=2):
    points = [dict(pid="p1", quote="Each box holds three books.", locator="paragraph 1", source_name="a")]
    chapters = [dict(title="Packaging", overview="Count packed books.", points=points)]
    course = dict(goal="Use box counts.", guide_language="en")
    orig = [item(s) for s in ["How many per box?", "What is a box capacity?"][:n]]
    drafts = [dict(lesson_md="A box has three books.", summary_md="Count in groups.",
                   questions=practice.candidates(dict(questions=orig), points, True),
                   can_repair=True, citations=[writing._cite(points[0])])]
    quality = dict(practice_checks=[], warnings=[], degraded_chapters=[])
    new = [item("What is the stated capacity?", "application"),
           dict(item("Two boxes are packed and one is removed. How many books remain?", "recall"),
                explanation="Two boxes minus one leaves one box. It contains three books.")]
    producer = AsyncMock(return_value={"questions":new})
    review = AsyncMock(return_value={"chapters":[verdict(*ratings)]})
    solver = AsyncMock(side_effect=[solution(n), solution(2) if result is None else result])
    monkeypatch.setattr(practice, "chat_json", producer)
    monkeypatch.setattr(writing, "chat_json", review)
    monkeypatch.setattr(teaching, "chat_json", solver)
    asyncio.run(writing._assess_chapter(None,course,chapters,drafts,1,verdict(*([False]*n)),
                                       quality, {1:drafts[0]["citations"]}))
    assert producer.await_count == review.await_count == 1
    request = json.loads(producer.call_args.args[2])
    assert request["count"] == 2 and request["focus"] == "transfer"
    assert "correct_id" not in producer.call_args.args[2]
    assert all("correct_id" not in c.args[2] and "explanation" not in c.args[2] for c in solver.await_args_list)
    assert drafts[0]["lesson_md"] == "A box has three books."
    return drafts[0]["questions"], quality, quality["practice_checks"][0]


@pytest.mark.parametrize("n", [1, 2])
def test_real_transfer_wins_against_disguised_recall_without_a_new_round(monkeypatch,n):
    q, quality, stats = run(monkeypatch,n=n)
    assert [p["kind"] for p in q] == ["recall", "application"]
    assert q[0]["stem"] == "How many per box?" and q[1]["stem"].startswith("Two boxes")
    assert stats["added_questions"] == 2 - n and stats["transfer_recovered"]
    assert stats["verified_new"] == 2 and stats["verified_applications"] == 1
    assert not quality["warnings"]


def test_refill_success_without_any_transfer_never_silences_warning(monkeypatch):
    q,quality,stats = run(monkeypatch,ratings=(False, False))
    assert stats["verified_new"] == 2 and stats["repair"] == "verified"
    assert stats["verified_applications"] == 0 and not stats["transfer_recovered"]
    assert all(x["kind"] == "recall" for x in q) and quality["degraded_chapters"] == [1]


@pytest.mark.parametrize("bad", [LLMError("unknown"),dict(answers=[]),solution(1)])
def test_unverified_new_items_cannot_replace_verified_work(monkeypatch,bad):
    q, quality,stats = run(monkeypatch,result=bad)
    assert quality["warnings"] and not stats["transfer_recovered"]
    assert [x["stem"] for x in q]==["How many per box?", "What is a box capacity?"]


def test_an_extra_transfer_is_considered_before_candidate_cap():
    points = [dict(pid="p1", quote="Each box holds three books.", locator="paragraph 1",source_name="file")]
    items = [item("First?"), item("Second?"), item("Transfer?", "application")]
    q = practice.candidates(dict(questions=items), points, True)
    assert [x["stem"] for x in q] == ["First?", "Transfer?"]
