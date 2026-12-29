"""Four questions survive a real upload, generation, SQLite round trip and quiz."""

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, main, pipeline, prompts


FACTS = [
    "A full blue tray holds 4 cards.",
    "A full green tray holds 6 cards.",
    "A full yellow tray holds 8 cards.",
    "Each card needs 2 clips.",
    "Each tray needs 1 label.",
    "A full box holds 3 trays.",
]
IDS = [f"p{i}" for i in range(1, 7)]


def _item(kind, stem, options, key, explanation, refs):
    return dict(
        kind=kind, stem=stem, correct_id=key, explanation=explanation, point_ids=refs,
        options=[dict(id=k, text=v) for k, v in zip("abc", options, strict=True)],
        hint="Check which unit each rule counts.",
    )


ITEMS = [
    _item("recall", "Which full tray holds 6 cards?", ["Blue", "Green", "Yellow"], "b",
          "Green holds six cards. Blue holds fewer.", IDS[:3]),
    _item("recall", "What gets a label under the stated rule?", ["Each tray", "Each box", "Each card"], "a",
          "Labels are counted by tray, not by card.", ["p5"]),
    _item("application", "How many clips are needed for one full yellow tray?",
          ["8", "10", "16"], "c", "Eight cards need two clips each, so multiply.", ["p3", "p4"]),
    _item("application", "How many tray labels are needed for two full boxes of trays?",
          ["2", "6", "3"], "b", "Two boxes hold six trays, each needing a label.", ["p5", "p6"]),
]


@pytest.fixture
def generated(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_API_KEY", "offline-only")
    monkeypatch.setenv("LLM_BASE_URL", "https://fixture.invalid")
    queued = []
    monkeypatch.setattr(main, "start", queued.append)
    requests = []
    replies = [
        dict(points=[dict(span_id="s1", quote=text) for text in FACTS]),
        dict(title="Packing cards", chapters=[dict(title="Tray sizes", point_ids=IDS)]),
        dict(steps=[
            dict(text="Check the tray color to find its capacity.", point_ids=IDS[:3]),
            dict(text="Count clips per card, labels per tray and trays per box.", point_ids=IDS[3:]),
        ], summary_md="Start with the unit you are counting.", questions=ITEMS),
        dict(overview_ok=True, goal_gaps=[], chapters=[dict(index=1, lesson_ok=True, questions=[
            dict(index=i, supported=True, application=item["kind"] == "application")
            for i, item in enumerate(ITEMS, 1)
        ])]),
    ]

    async def respond(self, url, **kwargs):
        messages = kwargs["json"]["messages"]
        system = messages[0]["content"]
        data = json.loads(messages[1]["content"])
        requests.append((system, data))
        if system == prompts.SOLVE_SYSTEM:
            # Match the expected text, independent of the writer's option IDs.
            solved = []
            for q, text, item in zip(data["questions"], ["Green", "Each tray", "16", "6"], ITEMS, strict=True):
                matches = [o["id"] for o in q["options"] if o["text"] == text]
                solved.append(dict(index=q["index"], matches=matches, point_ids=item["point_ids"]))
            result = {"answers": solved}
        else:
            result = replies.pop(0)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(result)}}]})

    monkeypatch.setattr(httpx.AsyncClient, "post", respond)
    with TestClient(main.app) as client:
        upload = client.post("/api/shelf/upload", files={
            "files": ("packing.txt", " ".join(FACTS).encode(), "text/plain"),
        })
        course_id = client.post("/api/courses", json={
            "item_ids": [upload.json()["items"][0]["id"]], "goal": "Pack a print order.",
            "guide_language": "en",
        }).json()["id"]
        assert queued == [course_id]
        asyncio.run(pipeline._run(course_id))
        url = f"/api/courses/{course_id}"
        course = client.get(url).json()
        assert course["stage"] == "ready", course
        assert course["quality"]["sources"][0]["points"] == 6
        assert requests[2][1]["practice_target"] == 4
        assert len(requests[3][1]["chapters"][0]["questions"]) == 4
        assert len(requests) == 5 and requests[4][0] == prompts.SOLVE_SYSTEM and not replies
        assert len(requests[4][1]["questions"]) == 4
        assert all(set(q) == {"index", "stem", "options"} for q in requests[4][1]["questions"])
        [chapter] = course["chapters"]
        assert [c["quote"] for c in chapter["citations"]] == FACTS
        assert [q["kind"] for q in chapter["questions"]] == [item["kind"] for item in ITEMS]
        assert chapter["unlocked"] and not chapter["opened"]
        # Short notes deliberately generate one chapter. Add a locked reading
        # after generation to observe exactly when the next chapter opens.
        db.execute("INSERT INTO chapter VALUES (?,?,?,?,?,?,?,?,?)", (
            "next", course_id, 2, "Follow-up", "", "Review your packing list.", "", "[]", "[]",
        ))
        yield client, url, f"{url}/chapters/{chapter['id']}"


@pytest.mark.parametrize("wrong", [None, 2], ids=["perfect", "miss-third"])
def test_four_answers_unlock_once_and_never_skip(generated, wrong):
    client, url, chapter_url = generated
    quiz = chapter_url + "/quiz"
    later = url + "/chapters/next/open"
    assert client.post(chapter_url + "/open").status_code == 200
    for index, item in enumerate(ITEMS):
        assert client.post(later).status_code == 400
        before = client.get(url).json()
        chapter, locked = before["chapters"]
        assert chapter["opened"] and not chapter["cleared"]
        assert not locked["unlocked"] and not locked["lesson_md"]
        assert before["studied"] == before["quizzes_answered"] == 0
        assert before["questions_answered"] == index
        for hidden in chapter["questions"][index:]:
            assert not hidden["answered"] and not hidden["evidence"]
            assert all(not hidden[k] for k in (
                "correct_id", "explanation", "quote", "locator", "source_name", "choice"
            ))
        choice = "a" if index == wrong else item["correct_id"]
        payload = dict(question_index=index, option_id=choice)
        skipped = client.post(quiz, json={**payload, "question_index": index + 1})
        assert skipped.status_code == 409
        response = client.post(quiz, json=payload)
        assert response.status_code == 200
        answer = response.json()
        assert answer["question_index"] == index and answer["chapter_complete"] == (index == 3)
        assert answer["correct"] == (index != wrong)
        assert answer["correct_id"] == item["correct_id"]
        assert answer["explanation"] == item["explanation"] and answer["evidence"]
        assert client.post(quiz, json=payload).status_code == 409
        after = client.get(url).json()
        saved = after["chapters"][0]["questions"][index]
        assert saved["answered"] and saved["choice"] == choice
        assert saved["evidence"] == answer["evidence"]
        assert saved["explanation"] == answer["explanation"]
        assert after["questions_answered"] == index + 1
        assert after["questions_correct"] == index + 1 - int(wrong is not None and wrong <= index)

    completed, unlocked = after["chapters"]
    assert completed["quiz_answered"] and completed["cleared"]
    assert completed["quiz_correct"] == (wrong is None)
    assert after["studied"] == after["quiz_count"] == after["quizzes_answered"] == 1
    assert unlocked["unlocked"] and unlocked["lesson_md"]
    assert client.post(later).status_code == 200
