"""Synthetic boundary cases. Exercise the final review route, not just the helpers."""
import asyncio
from copy import deepcopy
from unittest.mock import AsyncMock

import pytest

from app import practice, revision, writing
from app.llm import LLMError
from app.time_bounds import boundary_issue


def facts(*text):
    return [dict(pid=f"p{i}",quote=s,source_name="record",locator="1") for i,s in enumerate(text,1)]


ROOMS = facts("The library closes at 17:00. No opening hours are listed.")
RATE = facts("Sessions are at most two hours. The first half hour is free.",
             "Each additional half hour costs 6 credits. There is no rounding rule.")


def issue(pts,stem,key,explanation="The maximum possible duration determines the charge."):
    return boundary_issue(dict(stem=stem,options=[dict(id="key",text=key)],correct_id="key",
                               explanation=explanation),pts)


@pytest.mark.parametrize("question,key,blocked", [
    ("Which hall can we enter at 13:45?", "The east hall",True),
    ("Which rooms will be open at 13:45?", "Both rooms will be open.",True),
    ("Can I enter at 11:30?","Only the west room can be entered.",True),
    ("Which hall can we enter at 13:45?", "Unknown", False),
    ("Assume both rooms open daily at 9:00. Which room can we enter at 15:00?", "The east room",False),
    ("Does the east hall close before 20:00?", "Yes.", False),
    ("Can we enter at 19:00?", "No, the library is closed.",False),
])
def test_opening(question,key,blocked):
    assert bool(issue(ROOMS,question,key)) is blocked


@pytest.mark.parametrize("scenario,blocked", [
    ("The class runs from 11:00 to 11:30.",False),
    ("The class runs from 09:20 to 10:20.",False),
    ("The class runs from 11:00 to 11:45.",True),
    ("The class runs from 10:15 to 12:00.",True),
    ("The class starts at 11:40 and ends at 12:40.",False),
    ("A booking from 10:30.",True),
    ("A session starting at 09:10. There is a two hour limit.",True),
    ("The session starts at 11:40 and uses the full period.",False),
    ("The class starts at 09:00 and lasts one hour.",False),
    ("Assume every partial period counts. Book from 10:00 to 10:49.",False),
])
def test_explicit_time_or_missing_tariff(scenario,blocked):
    ask=scenario+" What is the total cost?"
    assert bool(issue(RATE,ask,"6 credits")) is blocked
    assert not issue(RATE,ask,"It depends on the duration.")


def test_upper_bound_is_a_valid_question():
    assert not issue(RATE,"A booking starts at 09:00. What is the maximum fee?","18 credits")
    assert not issue(RATE,"A booking from 10:00. What is the total cost?", "6 credits",
                     "A single session has a flat charge.")


def test_hypothetical_numbers_are_not_attributed_to_the_source():
    q=dict(kind="application",stem="Suppose 18 guests attend. What is the cost?",
           options=[dict(id="x",text="90")],correct_id="x",
           explanation="With 18 guests (p2), the total is 18 × 5 = 90.")
    assert practice._scenario_solution(q)=="With 18 guests, the total is 18 × 5 = 90."
    assert practice._scenario_solution(dict(q,kind="recall"))==q["explanation"]


CELL = facts("The queue starts with 11 older jobs.", "Then 5 new jobs join at the back.",
             "The worker completes 13 jobs in arrival order.", "There are no cancellations.")


def candidate():
    return dict(steps=[dict(text="Start with 11 older tasks and 5 new ones.",
                            point_ids=["p1","p2"]),
                       dict(text="The queue now has 985 jobs.",point_ids=["p3","p4"])],
                summary_md="Track the queue.", questions=[])


def test_recalculation_is_an_intermediate_candidate_only(monkeypatch):
    raw=candidate()
    course=dict(guide_language="en",title="Queue",goal="Count jobs")
    chapter=dict(points=CELL,title="Remaining jobs",overview="Count the jobs")
    base=deepcopy(chapter)
    send=AsyncMock(side_effect=[raw,{"updates":[dict(index=2,text="There are 708 jobs.")],
        "summary_md":"Track pending jobs."},{"overview_ok":False,
        "chapters":[dict(index=1,lesson_ok=False,questions=[])]}])
    monkeypatch.setattr(writing,"chat_json",send)
    result=asyncio.run(writing.lesson(None,course,chapter))
    assert result["revision"]["recomputed_example"] and not result["partial_lesson"]
    assert "16 − 13 = 3" in result["lesson_md"] and result["questions"]==[]
    assert "985" not in result["lesson_md"] and "708" not in result["lesson_md"]
    assert chapter==base
    plan=dict(title="Review",overview="Queue")
    quality=dict(degraded_chapters=[],warnings=[])
    drafts=[result]
    asyncio.run(writing.review(None,course,plan,[chapter],drafts,quality))
    assert send.await_count==3
    assert drafts[0]["excerpt_only"] and quality["degraded_chapters"]==[1]


def test_no_recovery_after_interruption():
    draft=asyncio.run(revision.repair_sections(None,{},CELL,candidate(),AsyncMock(side_effect=LLMError("stop"))))
    assert draft["partial_lesson"] and draft["revision"]["interrupted"]


def test_recomputation_needs_closed_facts_and_numeric_failure():
    assert revision.verified_example(CELL,True,{2:"unit_scope"},"") is None
    assert revision.verified_example(CELL,True,{2:"unproved_value"},"unsupported_claim") is None
    assert revision.verified_example(CELL[:-1],True,{2:"unproved_value"},"") is None
    assert revision.verified_example(CELL,True,{},"unproved_value") is None


@pytest.mark.parametrize("reason,extra", [
    ("clock_mismatch",""),("unproved_value","unstated_record_size"),
])
def test_closed_example_replaces_every_word_of_a_failed_derivation(reason,extra):
    verified=revision.verified_example(CELL,True,{2:reason},extra)
    assert verified and "16 − 13 = 3" in verified[0]
    assert not revision.verified_example(CELL+facts("At 18:00 the queue is reset."), True,{2:reason},extra)


@pytest.mark.parametrize("claim,bad",[
    ("The subgroup rate must differ from the overall rate.",True),
    ("The conditional share (40% of attendees) is different from the share of all respondents.",True),
    ("The overall pass rate has an unknown numerator (passes among non-attendees).",True),
    ("The overall share has an unknown numerator (known passes plus passes among nonattendees).",False),
    ("The conditional share may be different from the overall rate.",False),
    ("We cannot conclude that the subgroup rate must differ from the overall rate.",False),
    ("The conditional share is different from the overall share in definition, not necessarily in value.",False),
    ("The numerator for non-attendees is unknown.",False),
    ("总体通过率的分子就是未参训者的通过人数。",True),
    ("参训者通过率一定不等于总体通过率。",True),
    ("参训者通过率未必等于总体通过率。",False),
])
def test_different_denominators_do_not_imply_different_results(claim,bad):
    from app.reasoning_scope import lesson_issue
    source=facts("There were no test results for the non-attendees.","未记录未参训者的成绩。")
    assert (lesson_issue(claim,source)=="missing_group_scope")==bad
    assert not lesson_issue(claim,facts("The total is reported."))
