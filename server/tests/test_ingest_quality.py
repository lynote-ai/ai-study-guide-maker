"""Offline input-quality regressions. Office documents here are generated in memory."""

from io import BytesIO

import pytest
from app import parse
from app.parse import ParseError, parse_upload
from app.textutil import chunks, clip_spans, locate_quote, normalize
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches


def _save(document):
    data = BytesIO()
    document.save(data)
    return data.getvalue()


def test_short_slides_tables_and_missing_text_keep_page_numbers():
    deck = Presentation()
    blank = deck.slide_layouts[6]
    first = deck.slides.add_slide(blank)
    rect = (Inches(1), Inches(1), Inches(7), Inches(2))
    first.shapes.add_textbox(*rect).text = "Departure is at 07:25."
    deck.slides.add_slide(blank)
    last = deck.slides.add_slide(blank)
    table = last.shapes.add_table(2, 2, *rect).table
    table.cell(0, 0).text = "Route"
    table.cell(0, 1).text = "Stop"
    table.cell(1, 0).text = "North"
    table.cell(1, 1).text = "River bridge"
    spans = parse_upload("field-trip.pptx", _save(deck))
    assert [s["locator"] for s in spans] == ["slide 1", "slide 3"]
    assert "slide 2" in spans[0]["warning"]
    assert locate_quote("Departure is at 07:25.", spans) is spans[0]
    assert "North | River bridge" in spans[1]["text"]


def test_short_chinese_statements_are_verbatim_evidence():
    facts = ["最晚还车时间是十八点。", "前半小时不计费。", "其后每半小时收费两元。"]
    spans = parse_upload("bike.md", "\n\n".join(facts).encode())
    for fact in facts:
        assert locate_quote(fact, spans) is spans[0]
    assert locate_quote(" ".join(facts[1:]), spans) is spans[0]
    assert locate_quote("半小时不计费。", spans) is None
    assert locate_quote("最晚还车时间是十九点。", spans) is None


@pytest.mark.parametrize(
    "fragment", ["07:25.", "班车时刻", "# Weekly Schedule.", "Weekly Schedule.", "is at 07:25.", "二〇二六。"]
)
def test_values_headings_and_partial_claims_do_not_become_evidence(fragment):
    span = {"text": "# Weekly Schedule.\n班车时刻\nDeparture is at 07:25.\n二〇二六。"}
    assert locate_quote(fragment, [span]) is None


@pytest.mark.parametrize("extension", ["txt", "csv", "xlsx"])
def test_long_consecutive_rows_not_truncated(extension):
    lines = [f"Item {i:03d} was recorded at station {i:03d} on a clear afternoon." for i in range(240)]
    if extension == "xlsx":
        workbook = Workbook()
        for line in lines:
            workbook.active.append([line])
        data = _save(workbook)
    else:
        data = "\n".join(lines).encode()
    spans, warning = clip_spans(parse_upload("notes." + extension, data))
    assert not warning
    assert [line for span in spans for line in span["text"].splitlines()] == lines
    if extension != "txt":
        assert spans[-1]["locator"].endswith("-240")


def test_page_splitting_preserves_locator_and_tail():
    text = ("The river level is below the bridge. " * 300) + "Read the last gauge at dusk."
    spans = parse._finalize([{"text": text, "locator": "p. 17"}])
    assert {s["locator"] for s in spans} == {"p. 17"}
    assert normalize(" ".join(s["text"] for s in spans)) == normalize(text)
    assert not spans[0].get("warning")


def test_storage_has_a_hard_cap_and_signals_loss():
    spans = parse_upload("notes.txt", b"HEAD" + b"x" * 202_000 + b"TAIL")
    assert sum(len(span["text"]) for span in spans) <= parse.MAX_TEXT_CHARS
    assert "File limit" in spans[0]["warning"]
    assert spans[0]["text"].startswith("HEAD") and spans[-1]["text"].endswith("TAIL")


def test_balanced_sampling_keeps_both_ends_and_later_sources():
    many = [
        {"material_id": source, "material_name": "same.txt", "text": str(i).ljust(4800, "."), "index": i}
        for source, count in [("a", 18), ("b", 3), ("c", 2)]
        for i in range(count)
    ]
    kept, warning = clip_spans(many)
    assert len(kept) == 8 and "8 of 23" in warning
    assert all(span in many for span in kept)
    keys = [(s["material_id"], s["index"]) for s in kept]
    assert keys == sorted(keys)
    for source, tail in [("a", 17), ("b", 2), ("c", 1)]:
        assert {0, tail} <= {span["index"] for span in kept if span["material_id"] == source}


def test_many_sources_sample_across_the_whole_collection():
    sources = [{"material_name": str(i), "text": "x" * 5000} for i in range(12)]
    kept, warning = clip_spans(sources)
    assert warning and len(chunks(kept)) == 8
    assert kept[0] == sources[0] and kept[-1] == sources[-1]


def test_one_oversized_span_can_never_exceed_the_batch_limit():
    spans = [{"material_id": "one", "locator": "section 1", "text": "X" * 15_000}]
    kept, warning = clip_spans(spans)
    assert not warning and all(s["material_id"] == "one" for s in kept)
    assert "".join(s["text"] for s in kept) == spans[0]["text"]
    assert all(sum(len(s["text"]) for s in group) <= 6500 for group in chunks(kept))
    kept, warning = clip_spans(spans, max_chars=500, max_batches=1)
    assert warning and sum(len(s["text"]) for s in kept) <= 500


@pytest.mark.parametrize("ext", ["pptx", "xlsx", "docx", "pdf"])
def test_unreadable_binary_has_a_useful_error(ext):
    with pytest.raises(ParseError, match="Could not read"):
        parse_upload(f"lecture.{ext}", b"invalid document")
