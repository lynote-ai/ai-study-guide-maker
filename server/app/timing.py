"""Bounded, per-generation diagnostics. No prompts, URLs, identifiers or exception text."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

import httpx


def _operation(system: str) -> str:
    # These modules also import the client. Resolve their constants only at call time.
    from . import prompts
    from .practice import REPAIR_SYSTEM
    from .revision import REVISION_SYSTEM

    if system == REPAIR_SYSTEM:
        return "practice"
    if system == REVISION_SYSTEM:
        return "revise"
    if system == prompts.EXTRACT_SYSTEM:
        return "extract"
    if system == prompts.SOLVE_SYSTEM:
        return "solve"
    for prompt, label in ((prompts.ARRANGE_SYSTEM, "plan"), (prompts.LESSON_SYSTEM, "write"),
                          (prompts.REVIEW_SYSTEM, "review")):
        if system in (prompt, prompts.for_course(prompt, {"guide_language": "en"})):
            return label
    return "other"


def _counts():
    return dict(requests=0, errors=0, timeouts=0, unknown=0, truncated=0, request_ms=0)


def _ms(start: float, end: float) -> int:
    return max(0, round((end - start) * 1000))


class GenerationTiming:
    """Stage time is wall time. Request time is a subset, including retries."""

    def __init__(self, enqueued: float | None = None):
        self.started = perf_counter()
        self.queue_ms = _ms(enqueued, self.started) if enqueued is not None else 0
        self.stages = {}
        self.operations = {}
        self.total = _counts()

    @contextmanager
    def stage(self, name: str):
        row = self.stages.setdefault(name, dict(elapsed_ms=0, requests=0))
        started, before = perf_counter(), self.total["requests"]
        try:
            yield
        finally:
            row["elapsed_ms"] += _ms(started, perf_counter())
            row["requests"] += self.total["requests"] - before

    def record(self, system: str, started: float, *, status: int = 0, error: BaseException | None = None):
        elapsed = _ms(started, perf_counter())
        # An adapter may wrap a transport exception. Never persist the exception itself.
        cause = error
        for _ in range(3):
            if cause is None or isinstance(cause, (httpx.TransportError, TimeoutError, asyncio.CancelledError)):
                break
            cause = cause.__cause__ or cause.__context__
        timeout = isinstance(cause, (httpx.TimeoutException, TimeoutError)) or status in (408, 504)
        preflight = isinstance(cause, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))
        unknown = not preflight and (
            timeout or isinstance(cause, (httpx.TransportError, asyncio.CancelledError)) or status in (502, 524)
        )
        row = self.operations.setdefault(_operation(system), _counts())
        for entry in (self.total, row):
            entry["requests"] += 1
            entry["errors"] += int(error is not None or status >= 400)
            entry["timeouts"] += int(timeout)
            entry["unknown"] += int(unknown)
            entry["request_ms"] += elapsed

    def truncated(self, system: str) -> None:
        """Mark a completed HTTP request with an incomplete output, counted once."""
        self.total["truncated"] += 1
        self.operations.setdefault(_operation(system), _counts())["truncated"] += 1

    def snapshot(self) -> dict:
        return dict(queue_ms=self.queue_ms, elapsed_ms=_ms(self.started, perf_counter()),
                    stages=self.stages, operations=self.operations, **self.total)


active: ContextVar[GenerationTiming | None] = ContextVar("generation_timing", default=None)
