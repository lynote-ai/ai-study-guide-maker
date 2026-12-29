"""Verbatim evidence checks and bounded, source-aware sampling."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Iterator
from typing import TypeVar

BATCH_CHARS = 6500
_T = TypeVar("_T")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|(?<=[。！？])\s*")
_CJK = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")
_HEADING = re.compile(r"^#{1,6}\s")
_COUNT_DIGITS = re.compile(r"[零〇一二两三四五六七八九十百千万亿]+")
_END = re.compile(r"""[.!?。！？]["'”’」』)]*$""")


def normalize(text: str) -> str:
    return " ".join((text or "").split())


def sentences(text: str) -> list[str]:
    parts = [part.strip() for part in _SENTENCE.split(text or "") if part.strip()]
    return parts or ([text.strip()] if text and text.strip() else [])


def note_statements(text: str, *, pdf: bool = False) -> list[str]:
    """Keep complete short paragraphs together, including qualifiers and dialogue."""
    rows = []
    for raw in text.splitlines():
        line = normalize(raw)
        if not line or _HEADING.match(line):
            continue
        if pdf and rows and re.search("[a-z,]$", rows[-1]) and line[0].islower():
            rows[-1] += " " + line
        else:
            rows.append(re.sub(r"^[-*•]\s+", "", line))
    if any("|" in row or not re.search(r"""[.。]["'”’」』)]*$""", row) for row in rows):
        return []  # Leave tables, fragments and questions to the extractor.
    # A single paragraph needs sentence boundaries to expose individual facts.
    # Ambiguous punctuation (abbreviations, quoted dialogue, numbered lists)
    # stays intact. Never split inside a decimal, time, or a quoted statement.
    if len(rows) == 1 and not re.search(
        r"""["“”「」『』]|\b(?:[A-Za-z]|Dr|Ms|Mr|Mrs|Prof|etc)\. |^\d+\. """, rows[0]
    ):
        parts = sentences(rows[0])
        if all(part.endswith((".", "。")) for part in parts):
            return parts
    return rows


def locate_quote(quote: str, spans: list[dict]) -> dict | None:
    """Allow short complete sentences, but never a bare value or a clipped phrase."""
    folded = normalize(quote)
    if not folded or _HEADING.match(folded) or not any(ch.isalpha() for ch in _COUNT_DIGITS.sub("", folded)):
        return None
    short = len(folded) < 24
    if short:
        # A short quote has to match a whole sentence in its original context.
        if not _END.search(folded):
            return None
        words = re.findall(r"[^\W\d_]{2,}", _CJK.sub(" ", folded))
        if len(_CJK.findall(folded)) < 4 and len(words) < 2:
            return None
    for span in spans:
        text = span.get("text") or ""
        if folded not in normalize(text):
            continue
        if not short:
            return span
        # Require a complete beginning, including after a line break or list
        # marker. The quote can contain adjacent sentences or PDF line wraps.
        pattern = r"(?:^|[。！？]|[.!?](?=\s)|\n)\s*(?:[-*•]\s+)?"
        phrase = r"\s+".join(re.escape(word) for word in folded.split())
        if re.search(pattern + phrase + r"(?!\d)", text):
            return span
    return None


def split_text(text: str, limit: int) -> Iterator[str]:
    """Prefer line boundaries to preserve table rows. Never drop a long line's tail."""
    if limit < 1:
        raise ValueError("A positive character limit is required.")
    start = 0
    while start < len(text):
        end = min(start + limit, len(text))
        if end < len(text):
            line = text.rfind("\n", start, end)
            if line >= start:
                end = line + 1
            else:
                # Only break a word when there is no natural boundary in the window.
                cut = max(text.rfind(ch, start, end) for ch in ("。", "！", "？", ". ", "? ", "! "))
                if cut < start:
                    cut = max(text.rfind(ch, start, end) for ch in " \t")
                if cut >= start:
                    end = cut + 1
        piece = text[start:end].strip()
        if piece:
            yield piece
        start = end


def _bounded(spans: list[dict], limit: int) -> Iterator[dict]:
    for span in spans:
        text = span.get("text") or ""
        if len(text) <= limit:
            yield span
        else:
            for piece in split_text(text, limit):
                yield {**span, "text": piece}


def chunks(spans: list[dict], limit: int = BATCH_CHARS) -> list[list[dict]]:
    batches: list[list[dict]] = []
    current: list[dict] = []
    size = 0
    for span in _bounded(spans, limit):
        length = len(span.get("text") or "")
        if current and size + length > limit:
            batches.append(current)
            current = []
            size = 0
        current.append(span)
        size += length
    if current:
        batches.append(current)
    return batches


def _spread(items: list[_T]) -> Iterator[_T]:
    """Visit both ends first, then bisect the remaining gaps."""
    if not items:
        return
    yield items[0]
    if len(items) > 1:
        yield items[-1]
    gaps = deque([(0, len(items) - 1)])
    while gaps:
        left, right = gaps.popleft()
        if right - left < 2:
            continue
        middle = (left + right) // 2
        yield items[middle]
        gaps.extend(((left, middle), (middle, right)))


def _sampling_order(spans: list[dict]) -> list[int]:
    by_source: dict[str, list[int]] = {}
    for i, span in enumerate(spans):
        key = span.get("material_id") or span.get("material_name") or ""
        by_source.setdefault(key, []).append(i)
    # Round-robin across files, even if the first one alone fills the budget.
    groups = deque(_spread(indices) for indices in _spread(list(by_source.values())))
    order = []
    while groups:
        group = groups.popleft()
        index = next(group, None)
        if index is not None:
            order.append(index)
            groups.append(group)
    return order


def clip_spans(spans: list[dict], max_chars: int = 56000, max_batches: int = 8) -> tuple[list[dict], str]:
    """Keep a representative sample in source order within both hard limits."""
    if not spans:
        return [], ""
    if max_chars < 1 or max_batches < 1:
        return [], "The reading budget does not allow any source text."
    parts = list(_bounded(spans, min(BATCH_CHARS, max_chars)))

    def fits(items: list[dict]) -> bool:
        return sum(len(s.get("text") or "") for s in items) <= max_chars and len(chunks(items)) <= max_batches

    if fits(parts):
        return parts, ""

    # Adding another span cannot reduce the greedy batch count in source order.
    # Find the longest priority prefix that fits, without reordering the source.
    order = _sampling_order(parts)
    low, high = 0, len(parts)
    while low + 1 < high:
        mid = (low + high) // 2
        if fits([parts[i] for i in sorted(order[:mid])]):
            low = mid
        else:
            high = mid
    kept = [parts[i] for i in sorted(order[:low])]
    return kept, (
        f"Reading budget reached. Sampled {len(kept)} of {len(parts)} source passages. "
        "Some material was omitted."
    )
