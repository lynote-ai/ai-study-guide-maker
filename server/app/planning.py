"""Goal-directed extraction and bounded chapter planning."""

from __future__ import annotations

from .db import dump_json
from .llm import ConfigurationError, LLMError, chat_json
from .prompts import ARRANGE_SYSTEM, EXTRACT_SYSTEM, for_course
from .textutil import chunks, locate_quote, normalize, note_statements

MAX_POINTS = 40
MAX_CHAPTERS = 8
NOTE_CHARS = 1500
NOTE_POINTS = 12


def extract_message(goal: str, batch: list[dict]) -> str:
    return dump_json(
        {
            "goal": goal,
            "spans": [
                {
                    "span_id": s["id"],
                    "file": s["material_name"],
                    "locator": s["locator"],
                    "text": normalize(s["text"]),
                }
                for s in batch
            ],
        }
    )


def compact(value, limit: int, default: str = "") -> str:
    return (
        normalize(value)[:limit]
        if isinstance(value, str) and value.strip()
        else default
    )


def _ground(item, batch: list[dict]) -> dict | None:
    if not isinstance(item, dict) or not isinstance(item.get("quote"), str):
        return None
    quote = normalize(item["quote"])
    if len(quote) > 800:
        return None  # Never cut a condition off to fit a rendering limit.
    target = item.get("span_id")
    candidates = [s for s in batch if s["id"] == target] if target else batch
    span = locate_quote(quote, candidates)
    if span is None:
        return None
    priority = item.get("importance")
    return {
        "name": compact(item.get("name"), 120, quote[:70]),
        "quote": quote,
        "importance": priority
        if priority in ("core", "supporting", "supplementary")
        else "supporting",
        "source_name": span["material_name"],
        "material_id": span.get("material_id", span["material_name"]),
        "locator": span["locator"],
    }


def _select(points: list[dict]) -> list[dict]:
    """Keep the best-ranked point per material before filling the shared budget."""
    rank = {"core": 0, "supporting": 1, "supplementary": 2}
    ordered = sorted(points, key=lambda point: rank[point["importance"]])
    if len(ordered) <= MAX_POINTS:
        return ordered
    first = {}
    for i, point in enumerate(ordered):
        first.setdefault(point["material_id"], i)
    chosen = set(first.values())
    for i in range(len(ordered)):
        if len(chosen) >= MAX_POINTS:
            break
        chosen.add(i)
    return [ordered[i] for i in sorted(chosen)[:MAX_POINTS]]


def _short_note(spans: list[dict], proposed: list[dict]) -> list[dict]:
    """Use the complete text of a small note, never a model's reconstruction.

    A model may return a plausible excerpt that drops a qualifier or combines
    figures from two paragraphs. Use its labels only on exact matches. Keep
    the original reading order so revisions and their context stay together.
    """
    if sum(len(s["text"]) for s in spans) > NOTE_CHARS:
        return []
    labels = {
        (p["material_id"], p["locator"], p["quote"]): p for p in proposed
    }
    points = {}
    for span in spans:
        rows = note_statements(
            span["text"], pdf=span["material_name"].lower().endswith(".pdf")
        )
        if not rows:
            return []
        for quote in rows:
            point = _ground({"quote": quote}, [span])
            if point is None:
                return []  # Avoid silently omitting an unsupported line.
            key = (point["material_id"], point["locator"], point["quote"])
            points[key] = dict(labels.get(key, point), compact_note=True)
            if len(points) > NOTE_POINTS:
                return []
    if len(points) < 2:
        return []
    # A lone statement in a separate, unselected file may be a stray title.
    # Preserve the existing missing-source warning rather than declare it covered.
    sources = [p["material_id"] for p in points.values()]
    selected = {p["material_id"] for p in proposed}
    if any(sources.count(source) == 1 for source in set(sources) - selected):
        return []
    return list(points.values())


async def extract(
    cfg, spans: list[dict], goal: str = "", warnings: list[str] | None = None
) -> list[dict]:
    warnings = [] if warnings is None else warnings
    points = []
    seen = set()
    dropped = 0
    errors = []
    for batch in chunks(spans):
        files = ", ".join(dict.fromkeys(s["material_name"] for s in batch))
        try:
            payload = await chat_json(
                cfg, EXTRACT_SYSTEM, extract_message(goal, batch), max_tokens=2600
            )
        except ConfigurationError:
            raise
        except LLMError as exc:
            errors.append(exc)
            warnings.append(f"Extraction did not finish for part of {files}. {exc}")
            continue
        candidates = payload.get("points")
        if not isinstance(candidates, list) or not candidates:
            warnings.append(f"No verifiable facts returned for a section of {files}.")
            continue
        for item in candidates:
            point = _ground(item, batch)
            if point is None:
                dropped += 1
                continue
            fingerprint = (point["material_id"], point["quote"])
            if fingerprint not in seen:
                seen.add(fingerprint)
                points.append(point)
    if len(points) < 2 and errors:
        raise errors[0]
    if dropped:
        warnings.append(f"{dropped} proposed fact(s) did not pass the source check.")
    if len(points) > MAX_POINTS:
        warnings.append(
            f"Included {MAX_POINTS} of {len(points)} verified facts within the guide limit."
        )
    if not errors and len(points) <= MAX_POINTS:
        note = _short_note(spans, points)
        if note:
            return note
    return _select(points)


def arrange_message(course: dict, points: list[dict]) -> str:
    return dump_json(
        {
            "goal": course["goal"],
            "depth": course["depth"],
            "evidence": [
                {"id": p["pid"], "file": p["source_name"], "quote": p["quote"]}
                for p in points
            ],
        }
    )


async def arrange(cfg, course: dict, points: list[dict]) -> dict:
    try:
        plan = await chat_json(
            cfg,
            for_course(ARRANGE_SYSTEM, course),
            arrange_message(course, points),
            max_tokens=2000,
        )
    except ConfigurationError:
        raise
    except LLMError:
        plan = {}
    return {
        "title": compact(plan.get("title"), 180, course["title"] or "Study guide"),
        "overview": compact(plan.get("overview"), 600),
        "chapters": plan.get("chapters") or [],
    }


def _groups(points):
    # Four points by default, five near the global 40 point ceiling.
    size = max(4, (len(points) + MAX_CHAPTERS - 1) // MAX_CHAPTERS)
    for offset in range(0, len(points), size):
        group = points[offset : offset + size]
        yield {"title": group[0]["name"], "overview": "", "points": group}


def cover(
    plan: dict, points: list[dict], warnings: list[str] | None = None
) -> list[dict]:
    """Every kept point occurs exactly once, even after repairing an invalid outline."""
    remaining = {p["pid"]: p for p in points}
    chapters = []
    raw_chapters = plan.get("chapters")
    for raw in raw_chapters if isinstance(raw_chapters, list) else ():
        if not isinstance(raw, dict) or not isinstance(raw.get("point_ids"), list):
            continue
        group = []
        for pid in raw["point_ids"]:
            if isinstance(pid, str) and pid in remaining:
                group.append(remaining.pop(pid))
        if not group:
            continue
        if len(group) > 6:
            chapters.extend(_groups(group))
        else:
            chapters.append(
                {
                    "title": compact(raw.get("title"), 160, group[0]["name"]),
                    "overview": compact(raw.get("overview"), 400),
                    "points": group,
                }
            )
    if remaining:
        if warnings is not None:
            warnings.append(
                "The chapter plan was incomplete. Unplaced facts were grouped automatically."
            )
        chapters.extend(_groups(list(remaining.values())))
    if points and all(p.get("compact_note") for p in points):
        # Keep interdependent premises in source order, even across files. The
        # bounded text fits in one writing request. Preserve outline warnings.
        if len(chapters) == 1 and not remaining:
            return [{**chapters[0], "points": points}]
        return [
            {
                "title": compact(plan.get("title"), 160, points[0]["name"]),
                "overview": compact(plan.get("overview"), 400),
                "points": points,
            }
        ]
    if len(chapters) > MAX_CHAPTERS:
        ordered = [point for chapter in chapters for point in chapter["points"]]
        chapters = list(_groups(ordered))
    return chapters
