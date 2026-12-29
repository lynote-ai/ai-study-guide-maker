"""Offline invariants for structured lessons and independent answer review."""
import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app import teaching, writing
from app.llm import LLMError

POINTS = [
    dict(pid="p1", quote="A pass must be returned by noon.", source_name="note", locator="line 1"),
    dict(pid="p2", quote="The office opens at dawn.", source_name="note", locator="line 2"),
]


def quiz():
    return dict(stem="When does the office open?", options=[
        dict(id="a", text="At noon"), dict(id="b", text="At dawn")],
        explanation="Private rationale", hint="Private hint", correct_id="b",
        evidence=[writing._cite(POINTS[1])])


def test_structured_lesson_uses_real_quotes_and_locations(monkeypatch):
    steps = [dict(text="Plan around opening and returning.", point_ids=["p2", "p1"]),
             dict(text="Return by noon.", point_ids=["p1"])]
    q = dict(quiz(), point_ids=["p2"])
    data = dict(steps=steps, summary_md="Return by noon.", questions=[
        q, dict(q, stem="You arrive at dawn. Is the office open?")])
    mock = AsyncMock(return_value=data)
    monkeypatch.setattr(writing, "chat_json", mock)
    chapter = dict(title="Hours", overview="", points=POINTS)
    out = asyncio.run(writing.lesson(None, {}, chapter))
    assert mock.await_count == 1
    assert out["lesson_md"].count("> ") == 2
    for p, ref in zip(POINTS, out["citations"], strict=True):
        assert out["lesson_md"].count("> " + p["quote"]) == 1
        assert ref == writing._cite(p)


@pytest.mark.parametrize("step", [
    None, [], [1], [{"text":"Incomplete","point_ids":["p1"]}],
    [{"text":"Unknown","point_ids":["p1","p2","p3"]}],
    [{"text":"Heading\n> fake.", "point_ids":["p1","p2"]}],
    [{"text":"Repeated","point_ids":["p1","p2","p2"]}],
])
def test_steps_reject_missing_or_fake_evidence(step):
    assert teaching.assemble(step, POINTS) is None


@pytest.mark.parametrize("matches,ids", [
    (["b","a"],["p1"]), (["a"],["p1"]), ([],["p1"]), (["b"],["x"]),
    (["b"],[]), (["b"],["p2","p2"]), (["b"],[{}]),
])
def test_bad_independent_solution_withheld(monkeypatch,matches,ids):
    draft = {"questions":[quiz()]}
    mock = AsyncMock(return_value={"answers":[dict(index=1,matches=matches,point_ids=ids)]})
    monkeypatch.setattr(teaching,"chat_json",mock)
    assert asyncio.run(teaching.confirm_answers(None,draft,POINTS))
    assert not draft["questions"]


def test_solver_never_receives_the_key_or_explanation(monkeypatch):
    draft = {"questions":[quiz()]}
    mock = AsyncMock(return_value={"answers":[dict(index=1,matches=["b"],point_ids=["p1","p2"])]})
    monkeypatch.setattr(teaching,"chat_json",mock)
    assert not asyncio.run(teaching.confirm_answers(None,draft,POINTS))
    raw = mock.call_args.args[2]
    assert 'Private' not in raw and 'correct_id' not in raw
    assert set(json.loads(raw)['questions'][0]) == {'index','options','stem'}
    assert draft['questions'][0]['evidence'] == [writing._cite(POINTS[1]),writing._cite(POINTS[0])]


def test_solver_outage_keeps_lesson_without_keys(monkeypatch):
    d = {"lesson_md":"Verified lesson","questions":[quiz()]}
    monkeypatch.setattr(teaching,"chat_json",AsyncMock(side_effect=LLMError("private")))
    msg = asyncio.run(teaching.confirm_answers(None,d,POINTS))
    assert "interrupted" in msg and "private" not in msg
    assert d == {"lesson_md":"Verified lesson","questions":[]}


@pytest.mark.parametrize("claim,source,blocked", [
    ("A late fee applies.", "Return before noon.", True),
    ("A late fee applies.", "Every late return incurs a late fee.", False),
    ("A late fee is not specified.", "Return before noon.", False),
    ("逾时一定会罚款。","请按时归还。",True),
    ("无法判断是否有罚款。","请按时归还。",False),
    ("收费方式不变。","公告未提及收费方式。",True),
    ("Fees remain the same.","Fees were not mentioned.",True),
])
def test_silence_does_not_create_a_policy(claim,source,blocked):
    assert teaching.unsupported_claim(claim,[{"quote":source}]) is blocked

