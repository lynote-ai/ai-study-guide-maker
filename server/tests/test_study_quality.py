"""Regression checks for study results using local state only."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import db, main


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_API_KEY", "")
    with TestClient(main.app) as api:
        yield api


@pytest.fixture()
def guide(client):
    cid = client.post("/api/courses/sample").json()["id"]
    url = f"/api/courses/{cid}"
    chapters = client.get(url).json()["chapters"]
    return url, [f"{url}/chapters/{ch['id']}" for ch in chapters]


def test_sequential_quiz_rejects_bad_and_stale_answers(client, guide):
    url, chapters = guide
    quiz = chapters[0] + "/quiz"
    payload = {"question_index": 0, "option_id": "a"}
    assert client.post(quiz, json={**payload, "option_id": "missing"}).status_code == 400
    assert client.post(quiz, json={**payload, "question_index": 1}).status_code == 409
    assert client.post(quiz, json=payload).status_code == 200
    assert client.post(quiz, json={**payload, "option_id": "b"}).status_code == 409
    data = client.get(url).json()
    assert data["questions_answered"] == data["questions_correct"] == 1
    assert not data["chapters"][1]["unlocked"]
    assert data["chapters"][0]["questions"][1]["choice"] == ""
    assert client.post(quiz, json={"question_index": 1, "option_id": "b"}).status_code == 200
    data = client.get(url).json()
    assert data["questions_answered"] == 2 and data["questions_correct"] == 1
    assert data["quizzes_answered"] == 1 and data["quiz_count"] == 3
    assert data["chapters"][1]["unlocked"]


def test_concurrent_answers_can_only_change_one_row_once(client, guide, monkeypatch):
    url, chapters = guide
    read_state = main._ensure_state
    barrier = Barrier(2)

    def simultaneous(*args):
        row = read_state(*args)
        barrier.wait(timeout=5)
        return row

    def post(choice):
        return client.post(
            chapters[0] + "/quiz", json={"question_index": 0, "option_id": choice}
        ).status_code

    monkeypatch.setattr(main, "_ensure_state", simultaneous)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(post, ("a", "b"))) == [200, 409]
    assert client.get(url).json()["questions_answered"] == 1


def test_evidence_is_revealed_only_after_answer(client, guide):
    url, chapters = guide
    cid = chapters[0].split("/")[-1]
    row = db.query_one("SELECT * FROM chapter WHERE id = ?", (cid,))
    questions = db.load_json(row["questions_json"], [])
    evidence = db.load_json(row["citations_json"], [])[:2]
    questions[0].update(kind="application", evidence=evidence)
    db.execute("UPDATE chapter SET questions_json = ? WHERE id = ?", (db.dump_json(questions), cid))
    hidden = client.get(url).json()["chapters"][0]["questions"][0]
    assert hidden["kind"] == "application" and hidden["evidence"] == []
    assert hidden["correct_id"] == hidden["quote"] == ""
    answer = client.post(chapters[0] + "/quiz", json={"question_index": 0, "option_id": "a"})
    assert answer.json()["evidence"] == evidence
    revealed = client.get(url).json()["chapters"][0]["questions"]
    assert revealed[0]["evidence"] == evidence and not revealed[1]["evidence"]
    old = client.post(chapters[0] + "/quiz", json={"option_id": "a"}).json()
    assert old["evidence"][0]["quote"] == old["quote"]


def test_no_quiz_does_not_inflate_completed_quiz_count(client, guide):
    url, chapters = guide
    cid = url.split("/")[-1]
    quality = {
        "sources": [{"name": "Lecture", "spans": 5, "selected": 4, "points": 2}],
        "warnings": ["One passage was omitted."],
        "degraded_chapters": [1],
    }
    db.execute(
        "UPDATE course SET stage='partial', quality_json=?, warning=? WHERE id=?",
        (db.dump_json(quality), quality["warnings"][0], cid),
    )
    db.execute("UPDATE chapter SET questions_json = '[]' WHERE course_id = ?", (cid,))
    assert client.post(chapters[1] + "/open").status_code == 400
    assert client.put(chapters[1] + "/note", json={"text": "x"}).status_code == 400
    for path in chapters:
        assert client.post(path + "/open").status_code == 200
    data = client.get(url).json()
    assert data["quality"] == quality
    assert data["studied"] == 3
    assert data["quiz_count"] == data["quizzes_answered"] == data["questions_answered"] == 0
    assert all(ch["cleared"] and not ch["quiz_answered"] for ch in data["chapters"])


def test_note_version_and_length_guard(client, guide):
    url, chapters = guide
    note = chapters[0] + "/note"
    assert client.put(note, json={"text": "review", "previous_text": ""}).status_code == 200
    assert client.put(note, json={"text": "review", "previous_text": ""}).status_code == 200
    assert client.put(note, json={"text": "", "previous_text": ""}).status_code == 409
    assert client.put(note, json={"text": "z" * 8001}).status_code == 422
    assert client.get(url).json()["chapters"][0]["note"] == "review"
    assert client.put(note, json={"text": "", "previous_text": "review"}).status_code == 200


def test_retry_keeps_previous_notes_until_success(client, guide, monkeypatch):
    url, chapters = guide
    cid = url.split("/")[-1]
    starts = []
    monkeypatch.setenv("LLM_API_KEY", "local-stub")
    monkeypatch.setattr(main, "start", starts.append)
    db.execute("UPDATE course SET sample=0, warning='outdated' WHERE id=?", (cid,))
    client.put(chapters[0] + "/note", json={"text": "preserve me"}).raise_for_status()
    assert client.post(url + "/retry").status_code == 409
    db.execute("UPDATE course SET status='failed' WHERE id=?", (cid,))
    assert client.post(url + "/retry").status_code == 200
    assert client.post(url + "/retry").status_code == 409
    assert starts == [cid]
    data = client.get(url).json()
    assert data["warning"] == "" and data["quality"] == {} and data["chapters"] == []
    assert db.query_one("SELECT note FROM chapter_state WHERE course_id=?", (cid,))["note"] == "preserve me"
    assert client.delete(url).status_code == 200
    assert client.get(url).status_code == 404
    assert db.query_one("SELECT * FROM chapter_state WHERE course_id=?", (cid,)) is None


def test_mixed_upload_is_retriable_and_transcription_limit_applies(client, monkeypatch):
    good = ("files", ("good.txt", b"A lecture contains enough text for conventional parsing.", "text/plain"))
    bad = ("files", ("legacy.ppt", b"n/a", "application/octet-stream"))
    assert client.post("/api/shelf/upload", files=[good, bad]).status_code == 400
    assert client.get("/api/shelf").json()["items"] == []
    assert client.post("/api/shelf/upload", files=[good]).status_code == 200
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 16)
    audio = ("files", ("recording.mp3", b"z" * 17, "audio/mpeg"))
    response = client.post("/api/shelf/upload", files=[audio])
    assert response.status_code == 400 and "20 MB" in response.json()["detail"]
    assert len(client.get("/api/shelf").json()["items"]) == 1
