"""Read sources, keep verbatim points, arrange chapters, write lessons and quizzes."""

from __future__ import annotations

import asyncio
import threading
import uuid
from contextlib import AsyncExitStack
from datetime import datetime, timezone
from time import perf_counter

from . import timing
from .config import settings
from .db import commit_guide, dump_json, execute, load_json, query_all, query_one
from .llm import LLMError, chat_text, generation_client
from .planning import arrange, cover as _cover, extract
from .prompts import ASK_SYSTEM, for_course
from .textutil import clip_spans
from .validation import contains_han
from .writing import lesson, review

_tasks: set[asyncio.Task] = set()


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def start(course_id: str) -> None:
    """Run the pipeline off the request. Sync routes execute on a worker thread."""
    enqueued = perf_counter()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        threading.Thread(
            target=lambda: asyncio.run(_run(course_id, enqueued)), daemon=True
        ).start()
        return
    task = loop.create_task(_run(course_id, enqueued))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def _touch(course_id: str, **fields) -> bool:
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [now(), course_id]
    return bool(
        execute(
            f"UPDATE course SET {assignments}, updated_at = ? WHERE id = ? AND status = 'generating'",
            tuple(values),
        )
    )


def _materials(course_id: str, quality: dict) -> tuple[list[dict], dict]:
    materials = query_all(
        "SELECT id, name, spans_json FROM course_material WHERE course_id = ? ORDER BY name, rowid",
        (course_id,),
    )
    spans = []
    counts = {}
    for material in materials:
        name = material["name"]
        items = load_json(material["spans_json"], [])
        counts[material["id"]] = {
            "name": name,
            "spans": len(items),
            "selected": 0,
            "points": 0,
        }
        for item in items:
            if item.get("warning"):
                quality["warnings"].append(f"{name}: {item['warning']}")
            spans.append(
                {
                    "material_name": name,
                    "material_id": material["id"],
                    "locator": item.get("locator") or "source",
                    "text": item.get("text") or "",
                }
            )
    selected, warning = clip_spans(spans)
    if warning:
        quality["warnings"].append(warning)
    for i, span in enumerate(selected, 1):
        span["id"] = f"s{i}"
        counts[span["material_id"]]["selected"] += 1
    quality["sources"] = list(counts.values())
    return selected, counts


def _rows(course_id, chapters, drafts):
    return [
        (
            new_id(),
            course_id,
            index,
            chapter["title"],
            chapter["overview"],
            draft["lesson_md"],
            draft["summary_md"],
            dump_json(draft["citations"]),
            dump_json(draft["questions"]),
        )
        for index, (chapter, draft) in enumerate(zip(chapters, drafts, strict=True), 1)
    ]


async def _run(course_id: str, enqueued: float | None = None) -> None:
    cfg = settings()
    trace = timing.GenerationTiming(enqueued)
    token = timing.active.set(trace)
    quality = {"sources": [], "warnings": [], "degraded_chapters": []}
    warnings = quality["warnings"]
    resources = AsyncExitStack()
    try:
        course = query_one("SELECT * FROM course WHERE id = ?", (course_id,))
        if course is None or course["status"] != "generating":
            return
        if not cfg.llm_configured:
            raise LLMError(
                "Set LLM_API_KEY to generate a study guide from your own files."
            )
        _touch(course_id, stage="read", message="Reading your materials", progress=8)
        with trace.stage("read"):
            spans, counts = _materials(course_id, quality)
        if not spans:
            raise LLMError("No readable text was found in these materials.")
        _touch(
            course_id,
            stage="extract",
            message="Checking source passages against your goal",
            progress=20,
        )
        with trace.stage("extract"):
            await resources.enter_async_context(generation_client(cfg))
            points = await extract(cfg, spans, course["goal"], warnings)
        for i, point in enumerate(points, 1):
            point["pid"] = f"p{i}"
            counts[point["material_id"]]["points"] += 1
        for source in counts.values():
            if not source["points"]:
                warnings.append(
                    f"No verified points from {source['name']} were included."
                )
        if len(points) < 2:
            raise LLMError(
                f"Only {len(points)} verified point(s) remained. A guide needs at least two. "
                "Check the extracted text and source warnings."
            )
        if not _touch(
            course_id,
            stage="arrange",
            message="Grouping related facts and exceptions",
            progress=43,
            quality_json=dump_json(quality),
        ):
            return
        with trace.stage("arrange"):
            plan = await arrange(cfg, course, points)
            chapters = _cover(plan, points, warnings)
        if course.get("guide_language") == "en":
            # Automatic group titles may be extracted labels in the source language.
            for i, item in enumerate([plan, *chapters]):
                if contains_han(item["title"]):
                    item["title"] = f"Chapter {i}" if i else "Study guide"
                if contains_han(item["overview"]):
                    item["overview"] = ""
        drafts = []
        for i, chapter in enumerate(chapters, 1):
            if not _touch(
                course_id,
                stage="write",
                message=f"Writing chapter {i} of {len(chapters)}",
                progress=50 + int(35 * (i - 1) / len(chapters)),
            ):
                return
            with trace.stage("write"):
                drafts.append(await lesson(cfg, course, chapter))
        if not _touch(
            course_id,
            stage="write",
            progress=90,
            message="Checking answers and source support",
        ):
            return
        with trace.stage("review"):
            await review(cfg, course, plan, chapters, drafts, quality)
        quality["timing"] = trace.snapshot()
        commit_guide(
            course_id,
            _rows(course_id, chapters, drafts),
            title=plan["title"],
            overview=plan["overview"],
            quality=quality,
            stamp=now(),
        )
    except (Exception, asyncio.CancelledError) as exc:
        quality["timing"] = trace.snapshot()
        # Only our own error messages are safe to display. Never expose provider bodies.
        if isinstance(exc, LLMError):
            message = str(exc)
        elif trace.total["unknown"]:
            message = "Generation was interrupted. Check provider usage before retrying."
        else:
            message = "Generation was interrupted. Please retry."
        _touch(
            course_id,
            status="failed",
            stage="failed",
            message=message[:400],
            progress=100,
            quality_json=dump_json(quality),
            warning=" ".join(warnings),
        )
        if isinstance(exc, asyncio.CancelledError):
            raise
    finally:
        timing.active.reset(token)
        await resources.aclose()


async def answer_question(course: dict, chapter: dict, question: str) -> str:
    cfg = settings()
    citations = load_json(chapter["citations_json"], [])
    lines = [
        f"Chapter: {chapter['title']}",
        "",
        "Lesson:",
        chapter["lesson_md"],
        "",
        "Source quotes:",
    ]
    for citation in citations:
        lines.append(
            f"- {citation.get('source_name')} ({citation.get('locator')}): {citation.get('quote')}"
        )
    lines.extend(["", f"Learner question: {question.strip()}"])
    reply = await chat_text(
        cfg,
        for_course(ASK_SYSTEM, course),
        "\n".join(lines),
        max_tokens=700,
        json_mode=False,
    )
    if course.get("guide_language") == "en":
        prose = reply
        for citation in citations:
            for field in ("quote", "source_name", "locator"):
                if citation.get(field):
                    prose = prose.replace(citation[field], "")
        if contains_han(prose):
            raise LLMError("The response was not in English. Please try again.")
    return reply
