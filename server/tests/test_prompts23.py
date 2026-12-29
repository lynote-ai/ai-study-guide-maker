"""Offline contract checks for prompt examples, not a score for generated lessons."""

import json

import pytest

from app import prompts, teaching, validation, writing


def _example(system):
    return json.JSONDecoder().raw_decode(system, system.index("{"))[0]


@pytest.mark.parametrize("language", ["source", "en"])
def test_lesson_review_and_solver_examples_are_compatible(language):
    course = {"guide_language": language}
    lesson = prompts.for_course(prompts.LESSON_SYSTEM, course)
    review = prompts.for_course(prompts.REVIEW_SYSTEM, course)
    assert "practice_target" in lesson
    assert "%s" not in lesson + review and "%%" not in lesson
    assert ("always_zh" in review) == (language == "source")

    points = [
        {"pid": "p1", "quote": "甲组先出发。", "source_name": "notes", "locator": "1"},
        {"pid": "p2", "quote": "乙组随后出发。", "source_name": "notes", "locator": "2"},
    ]
    draft = _example(lesson)
    body = teaching.assemble(draft["steps"], points)
    assert not validation.validate_lesson(body, draft["summary_md"], points)
    [question] = validation.questions(draft["questions"], points)

    [check] = _example(review)["chapters"][0]["questions"]
    approved = writing._approved_question(question, check, 1, {}, english=language == "en")
    assert approved is not None
    [solution] = _example(prompts.SOLVE_SYSTEM)["answers"]
    # The independent solver's format must not suggest the writer's example key.
    assert solution["matches"] == ["<option id>"]
    solution["matches"] = [approved["correct_id"]]
    evidence = {p["pid"]: writing._cite(p) for p in points}
    answer = teaching._verified_answer(approved, solution, evidence)
    assert answer is not None
    assert answer["evidence"] == list(evidence.values())
