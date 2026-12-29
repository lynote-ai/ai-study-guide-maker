"""Rejected numerical prose never travels into the review or the published lesson."""
import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app import teaching, writing
from app.llm import LLMError

P = "Eight items are on the shelf."
S = "Two items are reserved and unavailable for sale."


async def exercise(monkeypatch, result, *, review=True, fake=False, supported=True):
    chapter = {"title":"Shelf","overview":"Inventory","points":[
        dict(pid="p1",quote=P,source_name="note",locator="1"),
        dict(pid="p2",quote=S,source_name="note",locator="1")]}
    ids = ["p1","p2"] if not fake else ["p1","fabricated"]
    question = dict(
        stem="How many items are available for sale?",kind="application",
        options=[{"id":"a","text":"6"},{"id":"b","text":"8"},{"id":"c","text":"10"}],
        correct_id="a",point_ids=["p1","p2"],hint="Account for the reservations.",
        explanation="Eight minus two leaves six items.")
    draft = dict(steps=[dict(text="Unverified claim: 99 items.",point_ids=ids)],
                 summary_md="Unverified claim: 99 items.",questions=[question])
    verdict = dict(overview_ok=True,goal_gaps=[],chapters=[dict(index=1,lesson_ok=True,
        questions=[dict(index=1,supported=supported,application=True)])])
    model = AsyncMock(side_effect=[draft,draft,verdict if review else LLMError("offline")])
    solve = AsyncMock(side_effect=[result])
    monkeypatch.setattr(writing, "chat_json", model)
    monkeypatch.setattr(teaching, "chat_json", solve)
    course = dict(goal="Find available stock.",title="Shelf")
    item = await writing.lesson(None,course,chapter)
    assert not item["questions"] and "99" not in str(item)
    quality = dict(warnings=[],degraded_chapters=[])
    records = [item]
    plan = dict(title="Shelf",overview="Check the inventory.")
    await writing.review(None,course,plan,[chapter],records,quality)
    assert quality["degraded_chapters"]==[1] and quality["warnings"]
    assert records[0]["lesson_md"]=="> "+P+"\n\n> "+S
    assert "99" not in str(records) and not plan["overview"]
    if not fake:
        request = json.loads(model.call_args.args[2])
        assert "99" not in str(request)
    return records[0], solve.await_count


def test_practice_survives_only_with_independent_confirmation(monkeypatch):
    result = {"answers":[{"index":1,"matches":["a"],"point_ids":["p1","p2"]}]}
    row, count = asyncio.run(exercise(monkeypatch,result))
    assert count==1 and len(row["questions"])==1 and row["source_practice"]


@pytest.mark.parametrize("result", [
    {}, LLMError("offline"), {"answers":[{"index":1,"matches":["b"],"point_ids":["p1"]}]},
    {"answers":[{"index":1,"matches":["a","b"],"point_ids":["p1","p2"]}]},
])
def test_unverified_practice_is_removed(monkeypatch,result):
    row,count = asyncio.run(exercise(monkeypatch,result))
    assert count==1 and row["excerpt_only"] and not row["questions"]


@pytest.mark.parametrize("options", [dict(fake=True),dict(review=False),dict(supported=False)])
def test_no_second_check_if_first_check_failed(monkeypatch,options):
    row,count = asyncio.run(exercise(monkeypatch,{},**options))
    assert count==0 and row["excerpt_only"] and not row["questions"]

