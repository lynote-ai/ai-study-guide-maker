"""Draft chapters from verified points and check them before publication."""

from __future__ import annotations

import random
import re

from . import practice
from .db import dump_json
from .llm import ConfigurationError, LLMError, chat_json
from .revision import repair_sections
from .reasoning_scope import lesson_issue
from .prompts import LESSON_SYSTEM, REVIEW_SYSTEM, for_course
from .teaching import INCOMPLETE, INTERRUPTED, assemble, confirm_answers, unsupported_claim
from .validation import contains_han, validate_lesson


def lesson_message(course: dict, chapter: dict) -> str:
    depth = (
        "Guided: explain how and why with a compact comparison or derivation when supported. "
        "Use up to 400 English words or 650 Chinese characters, fewer for simple evidence."
        if course.get("depth") == "guided"
        else "Overview: use a concise decision aid of up to 200 English words or 320 Chinese characters."
    )
    return dump_json(
        {
            "goal": course.get("goal", ""),
            "depth": depth,
            "practice_target": practice.target(chapter["points"]),
            "required_step_coverage": [p["pid"] for p in chapter["points"]],
            "chapter": chapter["title"],
            "objective": chapter["overview"],
            "points": [
                {"id": p["pid"], "quote": p["quote"], "file": p["source_name"], "locator": p["locator"]} for p in chapter["points"]
            ],
        }
    )


def _cite(point: dict) -> dict:
    return {key: point[key] for key in ("quote", "source_name", "locator")}


def _excerpt(chapter: dict) -> dict:
    """A reading-only result. No generated claims or quiz keys survive this fallback."""
    quotes = [point["quote"] for point in chapter["points"]]
    return {
        "lesson_md": "\n\n".join(f"> {quote}" for quote in quotes),
        "summary_md": "\n".join(f"- {quote}" for quote in quotes),
        "citations": [_cite(p) for p in chapter["points"]],
        "questions": [],
        "excerpt_only": True,
    }


async def lesson(cfg, course: dict, chapter: dict) -> dict:
    """One bounded repair for a malformed draft. A network failure is not a bad draft."""
    message = lesson_message(course, chapter)
    english = course.get("guide_language") == "en"
    points = chapter["points"]
    best = _excerpt(chapter)
    feedback = []
    defects = []
    pending = []
    numerical_rejections = 0
    locations = []
    for attempt in range(2):
        try:
            user = message
            if attempt:
                user += "\nRevise a rejected draft from scratch. Fix: " + " ".join(
                    feedback
                )
            draft = await chat_json(
                cfg, for_course(LESSON_SYSTEM, course), user, max_tokens=3600
            )
        except ConfigurationError:
            raise
        except LLMError as exc:
            best["notice"] = str(exc)
            break
        # Old response shapes still have to pass all original quote checks.
        body = assemble(draft["steps"], points) if "steps" in draft else draft.get("lesson_md")
        if "steps" in draft and body is None:
            feedback = [
                "Follow required_step_coverage. Explain each listed point in its own short "
                "step using its exact ID. Include exceptions and limits even when they "
                "do not change the answer. Do not include blockquotes."
            ]
            defects.append("step_coverage")
            continue
        summary = draft.get("summary_md")
        diagnostics = []
        feedback = validate_lesson(body, summary, points, diagnostics=diagnostics)
        locations.extend({"attempt": attempt + 1, **item} for item in diagnostics[:12])
        if not feedback:
            prose = re.sub(r"(?m)^ {0,3}>.*$", "", body)
            scope_problem = lesson_issue(prose + "\n" + summary, points)
            if scope_problem:
                feedback = ["Check " + scope_problem + " against the source. Keep fixed amounts separate and preserve unknowns."]
            elif not prose.strip() or unsupported_claim(prose + "\n" + summary, points):
                feedback = ["Explain only what follows from the evidence. Do not invent fees or consequences."]
            elif english and (contains_han(prose + summary) or not re.search("[A-Za-z]", prose)):
                feedback = ["Write the lesson and summary in English. Preserve original blockquotes."]
        if feedback and "steps" in draft:
            # Use the existing second attempt for the smallest possible repair.
            revised = await repair_sections(cfg, course, points, draft, chat_json, retry=not attempt)
            if revised is not None:
                defects.extend(feedback)
                quiz = practice.candidates(draft, points, english)
                best = {
                    **revised, "citations": [_cite(p) for p in points],
                    "questions": practice.combine(quiz, pending, practice.target(points)),
                    "can_repair": not revised["revision"].get("interrupted"),
                }
                break
        if feedback:
            defects.extend(feedback)
            # Only recover from numerical prose checks on a fully grounded,
            # structured draft. Never release the failed body or its summary.
            if "steps" in draft and all(msg.startswith((
                "Check numerical values", "Check the clock times"
            )) for msg in feedback):
                numerical_rejections += 1
                candidate = practice.candidates(draft, points, english)
                pending = practice.combine(pending, candidate, practice.target(points))
                feedback = [*feedback,
                    "Rebuild the explanation from the quotes. Write the operation before "
                    "using its result. Keep units outside equations. For time intervals "
                    "use HH:MM - HH:MM = N minutes. Avoid new examples in the lesson. "
                    "For code, explain bounds in words and derive any count explicitly."
                ]
            continue
        quiz = practice.candidates(draft, points, english)
        structured = "steps" in draft
        if structured:
            quiz = practice.combine(quiz, pending, practice.target(points))
        if best.get("excerpt_only") or len(quiz) >= len(best["questions"]):
            best = {
                "lesson_md": body.strip(),
                "summary_md": summary.strip(),
                "citations": [_cite(p) for p in points],
                "questions": quiz,
                "can_repair": structured,
            }
        if len(quiz) >= practice.target(points):
            break
        defects.append("quiz_shape_or_support")
        if structured:
            # Hold on to good teaching. Refill only after checking existing items.
            break
        feedback = [
            "Give two distinct supported questions with unique options, valid point_ids, a hint and an explanation."
        ]
    if numerical_rejections == 2 and not pending:
        # Both structured drafts covered the original evidence but neither
        # contained a usable exercise. Ask once using the passages alone.
        pending = await practice.propose(cfg, course, points, [], 2)
        defects.append("source_practice_requested")
    if best.get("excerpt_only") and not best.get("notice") and pending:
        # Kept outside questions until both independent checks succeed.
        best["pending_practice"] = pending
    best["draft_checks"] = list(dict.fromkeys(defects))
    if locations:
        best["diagnostics"] = locations
    return best


def _chapter_for_review(index: int, chapter: dict, draft: dict) -> dict:
    return {
        "index": index,
        "title": chapter["title"],
        "overview": chapter["overview"],
        "evidence": [dict(ref, position=i) for i, ref in enumerate(draft["citations"], 1)],
        "partial_lesson": bool(draft.get("partial_lesson")),
        "lesson": draft["lesson_md"],
        "summary": draft["summary_md"],
        "questions": [
            {
                "index": number,
                **{
                    key: q[key]
                    for key in ("stem", "options", "correct_id", "explanation", "hint")
                },
                "cited": [c["quote"] for c in q["evidence"]],
            }
            for number, q in enumerate(draft["questions"], 1)
        ],
    }


def _review_groups(chapters: list[dict], drafts: list[dict]):
    group = []
    size = question_count = 0
    for index, (chapter, draft) in enumerate(zip(chapters, drafts, strict=True), 1):
        if draft.get("excerpt_only"):
            continue
        item = _chapter_for_review(index, chapter, draft)
        length = len(dump_json(item))
        if group and (size + length > 44000 or question_count + len(item["questions"]) > 10):
            yield group
            group, size, question_count = [], 0, 0
        group.append(item)
        size += length
        question_count += len(item["questions"])
    if group:
        yield group


def _verdicts(items, expected: list[int]) -> dict:
    if not isinstance(items, list) or len(items) != len(expected):
        return {}
    indexed = {}
    for item in items:
        if not isinstance(item, dict) or type(item.get("index")) is not int:
            return {}
        indexed[item["index"]] = item
    return indexed if set(indexed) == set(expected) else {}


def _mark(quality: dict, index: int, message: str) -> None:
    if index not in quality["degraded_chapters"]:
        quality["degraded_chapters"].append(index)
    quality["warnings"].append(f"Chapter {index}: {message}")


_QUALIFIERS = {
    "none": "",
    "always_en": " Choose the answer that must be true in every allowed case.",
    "always_zh": " 请选择在所有符合题设的情况下都成立的答案。",
}
_POSITIONAL = re.compile(
    r"\b(above|below|former|latter|first option|second option|third option|fourth option)\b"
    r"|(?:option|choice|answer|选项|答案)\s*[A-D]\b|以上|下列各项|前者|后者|[前后]两项"
    r"|\b[A-D]\s*(?:and|or|与|和|、)\s*[A-D]\b",
    re.IGNORECASE,
)


def _approved_question(
    q: dict, check: dict, index: int, sources: dict, *, english: bool = False
) -> dict | None:
    """Resolve extra support only from verified passages the reviewer actually saw."""
    if check.get("supported") is not True or type(check.get("application")) is not bool:
        return None
    # Detailed rejections cannot be overridden by a blanket approval.
    keys = ("unique_ok", "evidence_ok", "explanation_ok")
    # A legacy verdict has no detailed fields. Never accept a partial set.
    if any(k in check for k in keys) and not all(check.get(k) is True for k in keys):
        return None
    # New reviewers must agree on both the solution and the hint. Older
    # providers may omit this pair, but a partial or conflicting pair fails.
    if "proof_choice" in check or "hint_ok" in check:
        if check.get("hint_ok") is not True or check.get("proof_choice") != q.get("correct_id"):
            return None
        if not isinstance(check.get("proof_choice"), str) or not check["proof_choice"].strip():
            return None
    qualifier = check.get("qualifier", "none")
    if not isinstance(qualifier, str) or qualifier not in _QUALIFIERS:
        return None
    if english and qualifier == "always_zh":
        qualifier = "always_en"
    extras = check.get("add_evidence", [])
    if not isinstance(extras, list) or len(extras) > 40:
        return None
    evidence = list(q["evidence"])
    for ref in extras:
        if not isinstance(ref, dict):
            return None
        chapter, position = ref.get("chapter"), ref.get("position")
        if type(chapter) is not int or type(position) is not int or chapter > index:
            return None
        available = sources.get(chapter, [])
        if not 1 <= position <= len(available):
            return None
        citation = available[position - 1]
        if citation not in evidence:
            evidence.append(citation)
    reviewed = {
        **q,
        "stem": q["stem"] if q["stem"].endswith(_QUALIFIERS[qualifier]) else q["stem"] + _QUALIFIERS[qualifier],
        "options": list(q["options"]),
        "evidence": evidence,
        "kind": "application" if check["application"] else "recall",
    }
    if practice.state_issue(reviewed):
        return None
    return reviewed


def _order_options(drafts: list[dict]) -> None:
    """Spread correct positions over a guide. Keep positional references and IDs intact."""
    eligible: dict[int, list[dict]] = {}
    for draft in drafts:
        for q in draft["questions"]:
            wording = [
                q["stem"],
                q["hint"],
                q["explanation"],
                *(o["text"] for o in q["options"]),
            ]
            if not any(_POSITIONAL.search(text) for text in wording):
                eligible.setdefault(len(q["options"]), []).append(q)
    for size, items in eligible.items():
        rng = random.Random(dump_json([q["stem"] for q in items]))
        positions = list(range(size))
        rng.shuffle(positions)
        slots = [positions[i % size] for i in range(len(items))]
        rng.shuffle(slots)
        for q, slot in zip(items, slots, strict=True):
            options = q["options"]
            correct = next(o for o in options if o["id"] == q["correct_id"])
            options.remove(correct)
            rng.shuffle(options)
            options.insert(slot, correct)


def _approved_batch(
    quiz: list[dict], verdict: dict, index: int, sources: dict, english: bool
) -> list[dict] | None:
    checks = _verdicts(verdict.get("questions"), list(range(1, len(quiz) + 1)))
    if len(checks) != len(quiz) or not isinstance(verdict.get("questions"), list):
        return None
    result = []
    for number, q in enumerate(quiz, 1):
        item = _approved_question(q, checks[number], index, sources, english=english)
        if item is not None:
            result.append(item)
    return result


async def _review_new(cfg, course, chapters, index, quiz) -> tuple[list[dict], str]:
    """Review proposed replacements against original passages, never a rejected draft."""
    if not quiz:
        return [], "no_candidates"
    chapter = chapters[index - 1]
    source = _excerpt(chapter)
    source.update(questions=quiz, summary_md="")
    item = _chapter_for_review(index, {"title": "", "overview": ""}, source)
    message = dump_json({
        "other_verified_quotes": [
            p["quote"] for j, ch in enumerate(chapters, 1) if j != index for p in ch["points"]
        ],
        "goal": course["goal"], "goal_complete_context": False,
        "title": "", "overview": "", "chapters": [item],
    })
    try:
        reply = await chat_json(cfg, for_course(REVIEW_SYSTEM, course), message, max_tokens=1200)
    except ConfigurationError:
        raise
    except LLMError:
        return [], "review_interrupted"
    check = _verdicts(reply.get("chapters"), [index]).get(index, {})
    if check.get("lesson_ok") is not True:
        return [], "unverified"
    approved = _approved_batch(
        quiz, check, index, {index: source["citations"]}, course.get("guide_language") == "en"
    )
    if not approved:
        return [], "no_approved_replacements"
    source["questions"] = approved
    reason = await confirm_answers(cfg, source, chapter["points"])
    return source["questions"], "some_unverified" if reason else "verified"


async def _assess_chapter(cfg, course, chapters, drafts, index, verdict, quality, sources):
    chapter, draft = chapters[index - 1], drafts[index - 1]
    points = chapter["points"]
    target = practice.target(points)
    original = draft["questions"]
    stats = {"chapter": index, "target": target, "candidates": len(original), "kept": 0}
    quality["practice_checks"].append(stats)
    if (verdict.get("lesson_ok") is not True or
            unsupported_claim(chapter["title"] + "\n" + chapter["overview"], points)):
        fallback = _excerpt(chapter)
        drafts[index - 1] = fallback
        stats["review"] = "lesson_withheld"
        # An explicit rejection of the lesson can accompany valid item verdicts.
        # Never salvage an incomplete review, or give a rejected item another vote.
        if verdict.get("lesson_ok") is False and draft.get("can_repair"):
            approved = _approved_batch(original, verdict, index, sources, course.get("guide_language") == "en")
            if approved:
                verified, status = await _review_new(cfg, course, chapters, index, approved)
                stats.update(recheck=status, kept=len(verified),
                             applications=sum(q["kind"] == "application" for q in verified))
                if verified:
                    fallback.pop("excerpt_only")
                    fallback.update(questions=verified, source_practice=True, summary_md="")
                    chapter.update(title=f"Source excerpts · {index}", overview="")
        _mark(quality, index, "The lesson could not be verified. Read the original passages.")
        return
    approved = _approved_batch(original, verdict, index, sources, course.get("guide_language") == "en")
    if approved is None:
        draft["questions"] = []
        stats["review"] = "incomplete"
        _mark(quality, index, "The practice review was incomplete.")
        return
    draft["questions"] = approved
    stats["approved"] = len(approved)
    reason = await confirm_answers(cfg, draft, points) if approved else ""
    kept = draft["questions"]
    stats["independently_verified"] = len(kept)
    needed = practice.shortfall(kept, target)
    had_application = any(q["kind"] == "application" for q in kept)
    stats["applications_before_repair"] = sum(q["kind"] == "application" for q in kept)
    # An interrupted or malformed answer check must not trigger more requests.
    interrupted = reason in (INCOMPLETE, INTERRUPTED)
    if needed and draft.get("can_repair") and not interrupted:
        transfer = not had_application
        proposed = await practice.propose(cfg, course, points, original, needed, transfer=transfer)
        verified, status = await _review_new(cfg, course, chapters, index, proposed)
        stats.update(repair=status, proposed=len(proposed), verified_new=len(verified),
                     repair_focus="transfer" if transfer else "practice",
                     verified_applications=sum(q["kind"] == "application" for q in verified))
        # Only a reviewer + blind solver can turn a candidate into a transfer task.
        # One slot: keep the first verified transfer, not the last fallback recall.
        if transfer:
            verified.sort(key=lambda q: q["kind"] != "application")
        kept = practice.combine(kept, verified, target)
        stats["added_questions"] = len(kept) - stats["independently_verified"]
        stats["transfer_recovered"] = transfer and any(q["kind"] == "application" for q in kept)
        draft["questions"] = kept
    stats.update(kept=len(kept), applications=sum(q["kind"] == "application" for q in kept))
    # Keep the existing release criterion. Report target fulfillment separately.
    if len(kept) < 2:
        _mark(quality, index, reason or f"{len(kept)} of 2 required practice questions passed review.")
    elif not stats["applications"]:
        _mark(quality, index, "Only recall questions are available.")


def _overview_result(result: dict, english: bool, warnings: list[str]) -> bool:
    gaps = result.get("goal_gaps")
    if isinstance(gaps, list):
        for gap in gaps[:3]:
            if isinstance(gap, str) and gap.strip():
                if english and contains_han(gap):
                    warnings.append("The reviewer flagged a possible gap in goal coverage.")
                else:
                    warnings.append("Goal to check: " + gap.strip()[:240])
    elif result:
        warnings.append("Goal coverage could not be reviewed.")
    return result.get("overview_ok") is True


async def _overview(cfg, course, plan, chapters, drafts, quality):
    """When reviews are split, audit the full outline with every original passage."""
    warnings = quality["warnings"]
    items = []
    for i, (chapter, draft) in enumerate(zip(chapters, drafts, strict=True), 1):
        items.append(_chapter_for_review(i, chapter, {**draft, "questions": []}))
    user = dump_json({
        "goal": course["goal"], "goal_complete_context": True,
        "title": plan["title"], "overview": plan["overview"], "chapters": items,
        "scope": "Check the whole guide and learning goal. Practice is reviewed separately.",
    })
    if len(user) > 47000:
        return False
    try:
        result = await chat_json(cfg, for_course(REVIEW_SYSTEM, course), user, max_tokens=1500)
    except ConfigurationError:
        raise
    except LLMError:
        return False
    checks = _verdicts(result.get("chapters"), list(range(1, len(items) + 1)))
    # A contradictory whole-guide reading invalidates the affected chapter.
    # Never retain an explicitly rejected lesson from an earlier batch.
    for i, check in checks.items():
        if check.get("lesson_ok") is False:
            drafts[i - 1] = _excerpt(chapters[i - 1])
            _mark(quality, i, "The final review found conflicting evidence.")
            for record in quality["practice_checks"]:
                if record["chapter"] == i:
                    record.update(kept=0, applications=0, review="global_conflict")
    return (_overview_result(result, course.get("guide_language") == "en", warnings)
            and bool(checks) and all(c.get("lesson_ok") is True for c in checks.values()))


async def review(
    cfg,
    course: dict,
    plan: dict,
    chapters: list[dict],
    drafts: list[dict],
    quality: dict,
) -> None:
    """Review a whole short guide together. A missing verdict never counts as approval."""
    warnings = quality["warnings"]
    english = course.get("guide_language") == "en"
    quality["practice_checks"] = []
    quality["draft_checks"] = [
        {"chapter": i, "reasons": draft["draft_checks"],
         "locations": draft.get("diagnostics", []), "revision": draft.get("revision")}
        for i, draft in enumerate(drafts, 1) if draft.get("draft_checks")
    ]
    for i, draft in enumerate(drafts, 1):
        pending = draft.pop("pending_practice", [])
        if draft.get("partial_lesson"):
            _mark(quality, i, "Some explanations or the summary could not be verified. Review the original passages.")
        if draft.get("excerpt_only") and pending:
            draft.pop("excerpt_only")
            draft["source_practice"] = True
            draft["questions"] = pending
            draft["summary_md"] = ""
            chapters[i - 1].update(title=f"Source excerpts · {i}", overview="")
            _mark(quality, i, "The lesson did not pass numerical checks. Read the original passages.")
        elif draft.get("excerpt_only"):
            _mark(
                quality,
                i,
                "Only source excerpts are available. "
                + draft.get("notice", "The draft failed validation."),
            )
    groups = list(_review_groups(chapters, drafts))
    overview_ok = False
    for group in groups:
        complete = len(group) == len(chapters)
        # Other sections, including excerpt-only chapters, may contain an
        # exception or a missing premise. They are context, never answer keys.
        present = {item["index"] for item in group}
        other = [
            c["quote"] for j, d in enumerate(drafts, 1) if j not in present
            for c in d["citations"]
        ]
        if len(dump_json(other)) + len(dump_json(group)) > 44000:
            # Never silently discard a condition or exception from the review.
            warnings.append("The evidence exceeds the review limit. Only the source passages are available.")
            for item in group:
                i = item["index"]
                drafts[i - 1] = _excerpt(chapters[i - 1])
                _mark(quality, i, "The complete review context was too large.")
            continue
        message = dump_json(
            {
                "other_verified_quotes": other,
                "goal": course["goal"],
                "goal_complete_context": complete,
                "title": plan["title"],
                "overview": plan["overview"],
                "chapters": group,
            }
        )
        try:
            result = await chat_json(
                cfg, for_course(REVIEW_SYSTEM, course), message, max_tokens=2400
            )
        except ConfigurationError:
            raise
        except LLMError as exc:
            warnings.append(f"Content review was interrupted. {exc}")
            result = {}
        if complete:
            overview_ok = _overview_result(result, english, warnings)
        checks = _verdicts(result.get("chapters"), [item["index"] for item in group])
        sources = {item["index"]: drafts[item["index"] - 1]["citations"] for item in group}
        for item in group:
            i = item["index"]
            await _assess_chapter(
                cfg, course, chapters, drafts, i, checks.get(i, {}), quality, sources
            )
    for i, draft in enumerate(drafts):
        if draft.get("source_practice") and not draft["questions"]:
            drafts[i] = _excerpt(chapters[i])
    if len(groups) > 1 and not any(
        d.get("excerpt_only") or d.get("source_practice") or d.get("partial_lesson") for d in drafts
    ):
        overview_ok = await _overview(cfg, course, plan, chapters, drafts, quality)
    _order_options(drafts)
    # Never repeat a rejected plan or unsupported chapter overview as a factual summary.
    if (not overview_ok or any(draft.get("excerpt_only") or draft.get("source_practice") or draft.get("partial_lesson") for draft in drafts)
            or unsupported_claim(plan["title"] + "\n" + plan["overview"],
                                 [p for ch in chapters for p in ch["points"]])):
        plan.update(title=course["title"], overview="")
        warnings.append(
            "The overall summary was withheld because it could not be checked against the full guide."
        )
    reviewed = {record["chapter"] for record in quality["practice_checks"]}
    for i, (chapter, draft) in enumerate(zip(chapters, drafts, strict=True), 1):
        if i not in reviewed:
            quality["practice_checks"].append({
                "chapter": i, "target": practice.target(chapter["points"]), "candidates": 0,
                "kept": 0, "review": "no_review",
            })
        if draft.get("excerpt_only"):
            chapter.update(title=f"Source excerpts · {i}", overview="")
