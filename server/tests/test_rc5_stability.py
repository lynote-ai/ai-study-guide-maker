"""No network. Use HTTPX's mock transport to exercise the real client lifecycle."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from app import llm, pipeline, practice, prompts, timing


CFG = SimpleNamespace(api_key="mock-key", model="test", base_url="https://mock.invalid",
                      llm_configured=True)


def _ok(content="{}", reason="stop"):
    return httpx.Response(
        200,
        headers={"Set-Cookie": "marker=sensitive; Path=/"},
        json={"choices": [{"message": {"content": content}, "finish_reason": reason}]},
    )


@pytest.fixture
def mock_pool(monkeypatch):
    create = httpx.AsyncClient
    clients = []
    requests = []
    replies = []

    def open_client(**kwargs):
        index = len(clients)

        async def send(request):
            requests.append((index, request))
            if replies:
                reply = replies.pop(0)
                if isinstance(reply, BaseException):
                    raise reply
                return reply
            return _ok()

        client = create(transport=httpx.MockTransport(send), **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(llm.httpx, "AsyncClient", open_client)
    yield clients, requests, replies
    assert all(c.is_closed for c in clients)
    assert not replies


@pytest.mark.parametrize("concurrency", [1, 3, 5])
def test_one_pool_per_guide_without_reusing_cookies(mock_pool, concurrency):
    clients, requests, _ = mock_pool

    async def guide(index):
        async with llm.generation_client(CFG):
            for system in (prompts.REVIEW_SYSTEM, prompts.SOLVE_SYSTEM, practice.REPAIR_SYSTEM,
                           prompts.REVIEW_SYSTEM, prompts.SOLVE_SYSTEM):
                await asyncio.sleep(0)
                assert await llm.chat_json(CFG, system, str(index)) == {}

    async def batch():
        await asyncio.gather(*(guide(i) for i in range(concurrency)))

    asyncio.run(batch())
    assert len(clients) == concurrency
    assert len(requests) == 5 * concurrency
    assert all("Cookie" not in request.headers for _, request in requests)
    for pool in range(concurrency):
        group = [json.loads(r.content)["messages"][1]["content"]
                 for i, r in requests if i == pool]
        assert len(group) == 5 and len(set(group)) == 1


def test_child_tasks_other_settings_and_standalone_calls_are_isolated(mock_pool):
    _, requests, _ = mock_pool
    other = SimpleNamespace(**{**vars(CFG), "api_key": "other"})

    async def chat(cfg):
        return await llm.chat_text(cfg, "system", "user")

    async def study():
        async with llm.generation_client(CFG):
            await chat(CFG)
            await chat(other)
            await asyncio.create_task(chat(CFG))
            await chat(CFG)
        await chat(CFG)

    asyncio.run(study())
    assert [i for i, _ in requests] == [0, 1, 2, 0, 3]
    assert requests[1][1].headers["Authorization"] == "Bearer other"


@pytest.mark.parametrize("limit", [1200, 1800])
def test_repair_length_retry_shares_pool_and_keeps_same_limit(mock_pool, limit):
    clients, requests, replies = mock_pool
    replies.extend([_ok('{"fragment":true}', "length"), _ok('{"compact":true}')])

    async def run():
        async with llm.generation_client(CFG):
            return await llm.chat_json(CFG, practice.REPAIR_SYSTEM, "only source", limit)

    trace = timing.GenerationTiming()
    token = timing.active.set(trace)
    try:
        assert asyncio.run(run()) == {"compact": True}
    finally:
        timing.active.reset(token)
    sent = [json.loads(r.content) for _, r in requests]
    assert len(clients) == 1
    assert [p["max_tokens"] for p in sent] == [limit, limit]
    assert "fragment" not in str(sent)
    assert trace.total["requests"] == 2
    assert trace.operations["practice"]["truncated"] == 1


def test_pause_during_retry_after_never_sends_again(mock_pool, monkeypatch):
    _, requests, replies = mock_pool
    replies.append(httpx.Response(429, headers={"Retry-After": "1"}))
    trace = timing.GenerationTiming()

    async def interrupted(_delay):
        trace.record(prompts.SOLVE_SYSTEM, llm.perf_counter(), error=httpx.ReadError("unconfirmed"))

    async def run():
        async with llm.generation_client(CFG):
            await llm.chat_json(CFG, practice.REPAIR_SYSTEM, "review")

    monkeypatch.setattr(llm.asyncio, "sleep", interrupted)
    token = timing.active.set(trace)
    try:
        with pytest.raises(llm.LLMError, match="paused"):
            asyncio.run(run())
    finally:
        timing.active.reset(token)
    assert len(requests) == 1 and trace.total["unknown"] == 1


def test_cancelled_in_flight_generation_marks_failure_and_releases_pool(mock_pool, monkeypatch):
    clients, requests, replies = mock_pool
    replies.append(asyncio.CancelledError("private transport detail"))
    saved = {}

    def update(course_id, **fields):
        saved.update(fields)
        return True

    async def extract(cfg, *_):
        await llm.chat_json(cfg, prompts.EXTRACT_SYSTEM, "private source")

    async def run():
        with pytest.raises(asyncio.CancelledError):
            await pipeline._run("mock")
        assert timing.active.get() is None
        assert clients[0].is_closed
        # The cancelled job cannot leave a paused trace or closed pool behind.
        assert await llm.chat_json(CFG, "other", "new prompt") == {}

    monkeypatch.setattr(pipeline, "settings", lambda: CFG)
    monkeypatch.setattr(pipeline, "query_one", lambda *_: dict(status="generating", goal="learn"))
    monkeypatch.setattr(pipeline, "_touch", update)
    monkeypatch.setattr(pipeline, "_materials", lambda *_: ([{}], {}))
    monkeypatch.setattr(pipeline, "extract", extract)
    asyncio.run(run())
    assert saved["status"] == saved["stage"] == "failed"
    assert "provider usage" in saved["message"] and "private" not in str(saved)
    report = json.loads(saved["quality_json"])["timing"]
    assert report["unknown"] == report["errors"] == report["requests"] == 1
    assert report["timeouts"] == 0
    assert [i for i, _ in requests] == [0, 1]
