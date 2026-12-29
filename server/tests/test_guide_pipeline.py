"""Offline transport-to-API tests for generation, review, and safe persistence."""

import asyncio
import json
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, main, pipeline, planning, prompts

GOAL = "Decide if the weekday shuttle will wait."
FIRST = "The weekday shuttle departs at 07:25."
SECOND = "Drivers never wait for late arrivals."


def draft():
    common = dict(
        options=[dict(id="a", text="Yes"), dict(id="b", text="No")],
        correct_id="b",
        hint="Look for a time and the rule about waiting.",
        explanation="The shuttle leaves at 07:25 and never waits.",
        point_ids=["p1", "p2"],
    )
    return dict(
        lesson_md=f"Check departure first.\n\n> {FIRST}\n\n> {SECOND}",
        summary_md="Do not be late.",
        questions=[
            dict(stem="Will the driver wait?", **common),
            dict(
                stem="You arrive at 07:26 on Monday. Can you catch it?",
                kind="application",
                **common,
            ),
        ],
    )


def verdict():
    return dict(
        overview_ok=True,
        goal_gaps=[],
        chapters=[
            dict(
                index=1,
                lesson_ok=True,
                questions=[
                    dict(index=1, supported=True, application=False),
                    dict(index=2, supported=True, application=True),
                ],
            )
        ],
    )


@pytest.fixture
def service(tmp_path, monkeypatch, request):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_API_KEY", "test-only")
    monkeypatch.setenv("LLM_BASE_URL", "https://fixture.invalid")
    monkeypatch.setattr(main, "start", lambda _: None)
    with TestClient(main.app) as client:
        upload = client.post(
            "/api/shelf/upload",
            files={
                "files": ("shuttle.txt", f"{FIRST} {SECOND}".encode(), "text/plain")
            },
        )
        key = upload.json()["items"][0]["id"]
        cid = client.post(
            "/api/courses",
            json={"goal": GOAL, "item_ids": [key], **getattr(request, "param", {})},
        ).json()["id"]
        responses = [
            dict(points=[dict(span_id="s1", quote=q) for q in (FIRST, SECOND)]),
            dict(
                title="Shuttle",
                chapters=[dict(title="Schedule", point_ids=["p1", "p2"])],
            ),
            draft(),
            verdict(),
        ]
        calls = []

        async def respond(self, url, **kwargs):
            calls.append(kwargs["json"])
            if kwargs["json"]["messages"][0]["content"] == prompts.SOLVE_SYSTEM:
                payload = json.loads(kwargs["json"]["messages"][1]["content"])
                assert all(set(q) == {"index", "stem", "options"} for q in payload["questions"])
                answer = {"answers": [
                    {"index": q["index"], "matches": ["b"], "point_ids": ["p1","p2"]}
                    for q in payload["questions"]
                ]}
            else:
                answer = responses.pop(0)
            if isinstance(answer, int):
                return httpx.Response(
                    answer, text="private provider detail", headers={"Retry-After": "0"}
                )
            return httpx.Response(
                200, json={"choices": [{"message": {"content": json.dumps(answer)}}]}
            )

        monkeypatch.setattr(httpx.AsyncClient, "post", respond)

        def run():
            asyncio.run(pipeline._run(cid))
            return client.get("/api/courses/" + cid).json()

        yield cid, responses, calls, run


@pytest.mark.parametrize("service", [{"guide_language": "en"}], indirect=True)
def test_english_output_preserves_chinese_sources(service, monkeypatch):
    cid, responses, calls, run = service
    first = "工作日班车在07:25发车。"
    second = "司机不会等迟到的人。"
    spans = [{"locator": "第一节", "text": first + second}]
    db.execute(
        "UPDATE course_material SET name=?, text=?, spans_json=? WHERE course_id=?",
        ("班车.txt", first + second, db.dump_json(spans), cid),
    )
    responses[0]["points"] = [dict(span_id="s1", quote=q) for q in (first, second)]
    responses[2]["lesson_md"] = f"Check departure first.\n\n> {first}\n\n> {second}"
    responses[3]["chapters"][0]["questions"][0]["qualifier"] = "always_zh"
    responses.insert(2, {**responses[2], "summary_md": "这段提要应改用英语。"})
    result = run()
    assert result["guide_language"] == "en" and result["stage"] == "ready"
    ch = result["chapters"][0]
    assert ch["summary_md"] == "Do not be late."
    assert [c["quote"] for c in ch["citations"]] == [first, second]
    assert ch["citations"][0] == dict(
        quote=first, source_name="班车.txt", locator="第一节"
    )
    assert ch["questions"][0]["stem"].endswith("every allowed case.")
    assert all("English" in c["messages"][0]["content"] for c in calls[1:])
    assert "Preserve original blockquotes" in calls[3]["messages"][1]["content"]

    async def answer(cfg, system, user, **kwargs):
        assert "English" in system and "班车.txt (第一节)" in user
        return "The bus departs at 07:25 (班车.txt, 第一节)."

    monkeypatch.setattr(pipeline, "chat_text", answer)
    row = db.query_one("SELECT * FROM chapter WHERE course_id=?", (cid,))
    assert "07:25" in asyncio.run(pipeline.answer_question(result, row, "几点发车？"))


@pytest.mark.parametrize("service", [{"guide_language": "en"}], indirect=True)
def test_english_mode_withholds_untranslated_questions(service):
    _, responses, _, run = service
    responses[2]["questions"][0]["hint"] = "中文提示"
    responses.insert(2, responses[2])
    responses[-1]["chapters"][0]["questions"] = [
        dict(index=1, supported=True, application=True)
    ]
    result = run()
    assert result["stage"] == "partial"
    assert len(result["chapters"][0]["questions"]) == 1
    assert "中文提示" not in str(result)


def test_invalid_language_is_rejected_before_creation(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with TestClient(main.app) as client:
        response = client.post(
            "/api/courses", json={"item_ids": ["x"], "guide_language": "bad"}
        )
        assert response.status_code == 422
        assert not client.get("/api/courses").json()["courses"]


def test_goal_and_evidence_reach_every_step(service):
    _, _, calls, run = service
    result = run()
    assert result["stage"] == "ready" and not result["warning"]
    assert result["guide_language"] == "source"
    assert result["quality"]["sources"][0]["points"] == 2
    assert [c["messages"][0]["content"] for c in calls] == [
        prompts.EXTRACT_SYSTEM,
        prompts.ARRANGE_SYSTEM,
        prompts.LESSON_SYSTEM,
        prompts.REVIEW_SYSTEM,
        prompts.SOLVE_SYSTEM,
    ]
    requests = [json.loads(c["messages"][1]["content"]) for c in calls]
    assert all(data["goal"] == GOAL for data in requests[:-1])
    assert set(requests[-1]) == {"evidence", "questions"}
    assert requests[-2]["chapters"][0]["questions"][1]["cited"] == [FIRST, SECOND]
    assert len(result["chapters"][0]["questions"]) == 2


@pytest.mark.parametrize("code", [401, 403, 404])
def test_no_retry_for_bad_configuration(service, code):
    _, responses, calls, run = service
    responses.insert(0, code)
    result = run()
    assert len(calls) == 1 and result["status"] == "failed"
    assert "private provider detail" not in str(result)


def test_transient_rate_limit_has_one_retry(service):
    _, responses, calls, run = service
    responses[0:0] = [429, 429]
    result = run()
    assert result["status"] == "failed" and len(calls) == 2
    assert "rate limiting" in result["message"]


@pytest.mark.parametrize(
    "failed", [{}, 503, {"chapters": [{"index": 1, "lesson_ok": False}]}]
)
def test_missing_or_failed_review_only_shows_sources(service, failed):
    _, responses, _, run = service
    responses[-1] = failed
    result = run()
    assert result["stage"] == "partial" and result["overview"] == ""
    assert result["quality"]["degraded_chapters"] == [1]
    ch = result["chapters"][0]
    assert not ch["questions"] and ch["lesson_md"] == f"> {FIRST}\n\n> {SECOND}"
    assert "private provider detail" not in str(result)


def test_withhold_question_and_surface_goal_gap(service):
    _, responses, _, run = service
    responses[-1]["chapters"][0]["questions"][1]["supported"] = False
    responses[-1]["goal_gaps"] = ["Check the exact departure."]
    result = run()
    assert len(result["chapters"][0]["questions"]) == 1
    assert result["stage"] == "partial" and "exact departure" in result["warning"]


def test_invented_fact_triggers_one_repair(service):
    _, responses, calls, run = service
    responses.insert(2, {**draft(), "summary_md": "Arrive at 09:30."})
    assert run()["stage"] == "ready"
    assert len(calls) == 6
    assert "clock times" in calls[3]["messages"][1]["content"]


def test_invalid_second_attempt_cannot_publish_bad_lesson(service):
    _, responses, calls, run = service
    responses[2:] = [{}, {}]
    result = run()
    assert result["stage"] == "partial" and len(calls) == 4
    assert not result["chapters"][0]["questions"]


def test_unrepresented_source_is_visible(service):
    cid, _, _, run = service
    db.execute(
        "INSERT INTO course_material VALUES (?,?,?,?,?,?)",
        (
            "another",
            cid,
            "z.txt",
            "txt",
            "Other",
            '[{"text":"An unrelated statement."}]',
        ),
    )
    result = run()
    assert result["stage"] == "partial" and "z.txt" in result["warning"]
    assert result["quality"]["sources"][1]["points"] == 0


def test_rollback_and_deleted_course_cannot_be_revived(service):
    cid, _, _, _ = service
    row = ("dup", cid, 1, "title", "", "", "", "[]", "[]")
    args = dict(title="Shuttle", overview="", quality={"warnings": []}, stamp="now")
    with pytest.raises(sqlite3.IntegrityError):
        db.commit_guide(cid, [row, row], **args)
    assert not db.query_all("SELECT * FROM chapter")
    assert (
        db.query_one("SELECT status FROM course WHERE id=?", (cid,))["status"]
        == "generating"
    )
    assert db.delete_guide(cid)
    assert not db.commit_guide(cid, [row], **args)
    assert not db.query_all("SELECT * FROM chapter")


def test_restart_on_legacy_database_preserves_existing_guides(service, tmp_path):
    cid, _, _, _ = service
    db.execute("UPDATE course SET status='ready' WHERE id=?", (cid,))
    db.execute("ALTER TABLE course DROP COLUMN quality_json")
    db.execute("ALTER TABLE course DROP COLUMN guide_language")
    db.execute("""INSERT INTO course SELECT 'interrupted', title,goal,depth,'generating',
               stage,message,progress,warning,overview,sample,created_at,updated_at FROM course""")
    db._db().close()
    db.connect(tmp_path / "learning-path.db")
    assert db.query_one(
        "SELECT status,quality_json,guide_language FROM course WHERE id=?", (cid,)
    ) == {"status": "ready", "quality_json": "{}", "guide_language": "source"}
    assert (
        db.query_one("SELECT status FROM course WHERE id='interrupted'")["status"]
        == "failed"
    )


def test_oversized_or_broken_plans_do_not_drop_or_repeat_points():
    points = [dict(pid=f"p{i}", name="Fact") for i in range(40)]
    for raw in [
        None,
        "bad",
        [{"point_ids": [p["pid"], p["pid"], "bad"]} for p in points],
    ]:
        grouped = planning.cover({"chapters": raw}, points)
        assert len(grouped) <= 8
        assert [p for group in grouped for p in group["points"]] == points


def reviewed(**fields):
    from app.writing import _approved_question

    evidence = [{"quote": "Earlier rate."}, {"quote": "Scope."}]
    q = dict(draft()["questions"][1], evidence=evidence[1:])
    check = dict(supported=True, application=True, **fields)
    return _approved_question(q, check, 2, {1: evidence[:1], 2: evidence[1:]})


def test_prior_chapter_support_is_resolved_and_order_is_stable():
    q = reviewed(
        add_evidence=[{"chapter": 1, "position": 1}, {"chapter": 2, "position": 1}]
    )
    assert [c["quote"] for c in q["evidence"]] == ["Scope.", "Earlier rate."]
    assert q["options"] == reviewed()["options"]
    assert [o["text"] for o in q["options"] if o["id"] == q["correct_id"]] == ["No"]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        [None],
        [{"chapter": 3, "position": 1}],
        [{"chapter": 1, "position": 0}],
        [{"chapter": 1, "position": True}],
        [{"chapter": 1, "position": 2}],
        [{"chapter": 0, "position": 1}],
        [{"chapter": True, "position": 1}],
    ],
)
def test_reviewer_cannot_supply_an_unverified_source(bad):
    assert reviewed(add_evidence=bad) is None


def test_qualifier_must_be_a_fixed_instruction():
    assert reviewed(qualifier="always_en")["stem"].endswith("every allowed case.")
    assert reviewed(qualifier="always_zh")["stem"].endswith("都成立的答案。")
    assert reviewed(qualifier="Invented material.") is None
    assert reviewed(qualifier=[]) is None


def test_avoid_reordering_options_with_positional_references():
    from app.writing import _approved_question

    q = dict(draft()["questions"][1], evidence=[{"quote": "First."}])
    q["options"].append({"id": "c", "text": "All of the above"})
    check = dict(supported=True, application=False)
    from app.writing import _order_options

    accepted = _approved_question(q, check, 1, {})
    _order_options([{"questions": [accepted]}])
    assert accepted["options"] == q["options"]


def test_correct_positions_are_spread_without_changing_keys():
    from app.writing import _order_options

    qs = [
        dict(draft()["questions"][0], stem=f"Does case {i} qualify?") for i in range(10)
    ]
    _order_options([{"questions": qs[:5]}, {"questions": qs[5:]}])
    assert sum(q["options"][0]["id"] == q["correct_id"] for q in qs) == 5
    for q in qs:
        assert (
            next(o["text"] for o in q["options"] if o["id"] == q["correct_id"]) == "No"
        )
