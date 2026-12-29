"""No network. Inspect transport attempts at the same boundary as the evaluation adapter."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from app import llm, pipeline, practice, prompts, revision, timing


FIRST = "The lab admits staff with a green badge."
SECOND = "Visitors cannot enter this lab."
CFG = SimpleNamespace(api_key="credential-marker", model="private-model",
                      base_url="https://example.invalid", llm_configured=True)


def responses():
    common = dict(options=[dict(id="a", text="Yes"), dict(id="b", text="No")],
                  hint="Check the visitor policy.", explanation=SECOND,
                  correct_id="b", point_ids=["p1", "p2"])
    return [
        dict(points=[dict(span_id="s1", quote=s) for s in (FIRST, SECOND)]),
        dict(title="Access", chapters=[dict(title="Entry", point_ids=["p1", "p2"])]),
        dict(steps=[dict(text="Start by distinguishing visitors and staff.", point_ids=["p1", "p2"])],
             summary_md="Only staff with green badges may enter.",
             questions=[dict(stem="Can visitors enter?", **common),
                        dict(stem="A visitor holds a green badge. May they enter?", kind="application", **common)]),
        dict(overview_ok=True, goal_gaps=[], chapters=[dict(index=1, lesson_ok=True, questions=[
            dict(index=1, supported=True, application=False),
            dict(index=2, supported=True, application=True),
        ])]),
        dict(answers=[dict(index=n, matches=["b"], point_ids=["p2"]) for n in (1, 2)]),
    ]


@pytest.fixture
def transport(monkeypatch):
    sends = []
    queue = []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        async def post(self, url, *, headers, json):
            sends.append(json["messages"][0]["content"])
            await asyncio.sleep(0)
            result = queue.pop(0)
            if isinstance(result, Exception):
                raise result
            if isinstance(result, int):
                return httpx.Response(result, headers={"Retry-After": "0"}, text="private-body")
            content = result if isinstance(result, str) else pipeline.dump_json(result)
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(llm.httpx, "AsyncClient", Client)
    return queue, sends


@pytest.fixture
def run(monkeypatch, transport):
    records = {}
    course = dict(title="private-title", status="generating", goal="private-goal", depth="guided")
    spans = [dict(id="s1", material_id="m1", material_name="private-file",
                  locator="section", text=FIRST + " " + SECOND)]

    def update(cid, **kw):
        records[cid] = kw
        return True

    def commit(cid, rows, **kw):
        records[cid] = dict(rows=rows, **kw)

    monkeypatch.setattr(pipeline, "settings", lambda: CFG)
    monkeypatch.setattr(pipeline, "_touch", update)
    monkeypatch.setattr(pipeline, "query_one", lambda *_: course)
    monkeypatch.setattr(pipeline, "commit_guide", commit)
    monkeypatch.setattr(pipeline, "_materials", lambda *_: (spans, {"m1": {"points": 0}}))

    async def generate():
        await pipeline._run("private-id", pipeline.perf_counter() - 1)
        assert timing.active.get() is None

    def execute(events):
        queue, sends = transport
        queue.extend(events)
        asyncio.run(generate())
        result = records["private-id"]
        quality = result.get("quality") or json.loads(result["quality_json"])
        report = quality["timing"]
        assert report["queue_ms"] >= 999
        assert report["requests"] == len(sends) == sum(x["requests"] for x in report["stages"].values())
        for secret in ("private-", "credential-marker", "example.invalid", FIRST, SECOND, "Authorization"):
            assert secret not in json.dumps(report)
        return result, quality, report

    return execute


def test_pipeline_success_records_stage_and_model_operations(run):
    result, quality, trace = run(responses())
    assert result["rows"] and not quality["warnings"]
    assert trace["requests"] == 5
    assert trace["errors"] == trace["timeouts"] == trace["unknown"] == 0
    assert {k: v["requests"] for k, v in trace["stages"].items()} == {
        "read": 0, "extract": 1, "arrange": 1, "write": 1, "review": 2,
    }
    assert set(trace["operations"]) == {"extract", "plan", "write", "review", "solve"}
    assert all(v["elapsed_ms"] >= 0 for v in trace["stages"].values())


@pytest.mark.parametrize("error", [
    httpx.ReadTimeout("private-timeout"), httpx.WriteTimeout("private-timeout"),
    TimeoutError("private-timeout"), 408, 504,
])
def test_timeout_keeps_only_checked_information_and_stops_all_model_calls(run, error):
    result, quality, trace = run(responses()[:2] + [error])
    assert quality["warnings"] and result["rows"]
    assert json.loads(result["rows"][0][-1]) == []
    assert trace["requests"] == 3
    assert trace["errors"] == trace["timeouts"] == trace["unknown"] == 1
    assert trace["operations"]["write"]["timeouts"] == 1
    assert "private-timeout" not in str(result)


def test_failed_extraction_persists_unconfirmed_attempt(run):
    result, quality, trace = run([httpx.ReadError("private-body")])
    assert result["status"] == "failed" and "private-body" not in str(result)
    assert trace["requests"] == trace["errors"] == trace["unknown"] == 1
    assert trace["timeouts"] == 0


def test_metered_adapter_can_wrap_a_timeout_without_losing_diagnostics(run):
    try:
        raise httpx.ReadTimeout("private-timeout")
    except httpx.ReadTimeout:
        try:
            raise llm.ConfigurationError("Transport interrupted.") from None
        except llm.ConfigurationError as exc:
            wrapped = exc
    result, _, trace = run(responses()[:3] + [wrapped])
    assert result["status"] == "failed"
    assert trace["operations"]["review"]["timeouts"] == 1
    assert trace["errors"] == trace["unknown"] == 1


@pytest.mark.parametrize("status", [400, 422, 429])
def test_explicit_refusal_preserves_bounded_retry_and_counts_both_requests(run, status):
    _, quality, report = run([status] + responses())
    assert not quality["warnings"]
    assert report["requests"] == 6 and report["errors"] == 1
    assert report["operations"]["extract"]["requests"] == 2
    assert report["unknown"] == 0


def test_valid_response_with_invalid_json_still_gets_format_retry(run):
    _, _, report = run(["not JSON"] + responses())
    assert report["requests"] == 6
    assert report["unknown"] == 0


def test_pause_is_scoped_to_one_generation(transport):
    queue, sends = transport
    queue.extend([httpx.ReadTimeout("interrupted"), {}, {}])

    async def call(fail):
        t = timing.GenerationTiming()
        token = timing.active.set(t)
        try:
            if fail:
                with pytest.raises(llm.LLMError, match="timed out"):
                    await llm.chat_json(CFG, prompts.REVIEW_SYSTEM, "private")
                with pytest.raises(llm.LLMError, match="paused"):
                    await llm.chat_json(CFG, practice.REPAIR_SYSTEM, "private")
            else:
                await llm.chat_json(CFG, practice.REPAIR_SYSTEM, "private")
                await llm.chat_json(CFG, revision.REVISION_SYSTEM, "private")
            return t.snapshot()
        finally:
            timing.active.reset(token)

    async def both():
        return await asyncio.gather(call(True), call(False))

    failed, ready = asyncio.run(both())
    assert len(sends) == 3
    assert failed["requests"] == failed["unknown"] == 1
    assert ready["requests"] == 2 and ready["unknown"] == 0
    assert set(ready["operations"]) == {"revise", "practice"}


def test_fixed_clock_repeated_stage_and_unrecognized_operation_never_expose_content(monkeypatch):
    clock = iter([0.25, 0.5, 0.75, 0.875, 1.0, 1.25, 1.5])
    monkeypatch.setattr(timing, "perf_counter", lambda: next(clock))
    trace = timing.GenerationTiming(0.0)
    with trace.stage("write"):
        trace.record("private-user-input", 0.5, status=200)
    with trace.stage("write"):
        pass
    result = trace.snapshot()
    assert result["elapsed_ms"] == 1250 and result["queue_ms"] == 250
    assert result["stages"]["write"] == {"elapsed_ms": 625, "requests": 1}
    assert result["request_ms"] == 250 and set(result["operations"]) == {"other"}
