"""Generation acceptance contracts. All cases are offline."""

import pytest
from app.validation import questions, validate_lesson

DEPARTURE = "The outbound ferry departs at 07:25 from the west pier."
EARLY = "Arrive at the pier ten minutes before departure."
POINTS = [
    {"pid": "p1", "quote": DEPARTURE, "source_name": "ferry.pptx", "locator": "slide 1"},
    {"pid": "p2", "quote": EARLY, "source_name": "rules.txt", "locator": "section 2"},
]
DRAFT = {
    "kind": "recall",
    "stem": "When does the ferry leave?",
    "options": [{"id": "a", "text": "07:25"}, {"id": "b", "text": "08:15"}],
    "correct_id": "a",
    "explanation": "The listed departure is 07:25.",
    "hint": "Check the departure field.",
    "point_ids": ["p1"],
}


def test_application_preserves_all_original_evidence_and_primary_fields():
    item = dict(
        DRAFT,
        kind="application",
        stem="At what time should you arrive at the pier?",
        options=[{"id": "a", "text": "07:15"}, {"id": "b", "text": "07:25"}],
        point_ids=["p2", "p1"],
        explanation="Subtract ten minutes from the departure time.",
        source_name="fake.md",
        locator="page 20",
        evidence=[{"quote": "a model-provided quote"}],
    )
    [question] = questions([item], POINTS)
    assert question["kind"] == "application"
    assert question["quote"] == EARLY
    assert question["locator"] == "section 2"
    assert question["source_name"] == "rules.txt"
    assert question["evidence"] == [
        {"quote": EARLY, "source_name": "rules.txt", "locator": "section 2"},
        {"quote": DEPARTURE, "source_name": "ferry.pptx", "locator": "slide 1"},
    ]


def test_legacy_quote_requires_one_matching_source():
    item = dict(DRAFT, quote=DEPARTURE.replace("ferry ", "ferry\n "))
    del item["kind"], item["point_ids"]
    [q] = questions([item], POINTS)
    assert q["quote"] == DEPARTURE and q["kind"] == "recall"
    ambiguous = [*POINTS, dict(POINTS[0], pid="p3", source_name="extra.txt")]
    assert not questions([item], ambiguous)
    assert not questions([dict(item, quote="Made up entirely.")], POINTS)
    [q] = questions([dict(item, point_ids=["p3"])], ambiguous)
    assert q["source_name"] == "extra.txt"


@pytest.mark.parametrize(
    "fields",
    [
        {"point_ids": []},
        {"point_ids": "p1"},
        {"point_ids": ["p1", "p1"]},
        {"point_ids": [{}]},
        {"point_ids": ["p1", "unknown"]},
        {"point_ids": None, "quote": DEPARTURE},
        {"quote": EARLY},
        {"quote": "07:25"},
        {"quote": "The ferry leaves at 08:15."},
        {"stem": " "},
        {"explanation": {}},
        {"hint": "\t"},
        {"kind": "essay"},
        {"options": {}},
        {"options": [None, None]},
        {"options": [{"id": "a", "text": "A"}]},
        {"options": [{"id": "a", "text": "Accept"}, {"id": "A", "text": "Reject"}]},
        {"options": [{"id": "a", "text": "Yes"}, {"id": "b", "text": "  ＹＥＳ "}]},
        {"options": [{"id": "a", "text": "x" * 301}, {"id": "b", "text": "X"}]},
        {"options": [{"id": x, "text": x} for x in "abcde"], "correct_id": "e"},
        {"correct_id": "unknown"},
        {"correct_id": "b", "explanation": "It departs at 08:15."},
        {"hint": "Choose option A: 07:25."},
        {"hint": "The answer is 07:25."},
        {"hint": "答案是（Ａ）。"},
        {"hint": "07:25"},
    ],
)
def test_invalid_question_is_removed_not_partially_repaired(fields):
    assert questions([dict(DRAFT, **fields)], POINTS) == []


def test_one_bad_item_does_not_discard_the_other_questions():
    item = dict(DRAFT, hint="Choose a time based on the schedule.")
    duplicate = dict(DRAFT, stem="When does  THE ferry leave？")
    assert questions("not an array", POINTS) == []
    kept = questions([None, {}, item, duplicate], POINTS)
    assert len(kept) == 1 and kept[0]["hint"] == item["hint"]


def test_lesson_requires_all_quotes_and_accepts_line_breaks():
    wrapped = DEPARTURE.replace(" at ", "\n> at ")
    lazy = EARLY.replace(" ten ", "\nten ")
    body = f"## Timetable\n\n> {wrapped}\n\n> {lazy}"
    assert not validate_lesson(body, "Leave at 7:25 AM.", POINTS)
    assert validate_lesson(f"> {DEPARTURE}", f"> {EARLY}", POINTS)
    assert validate_lesson(f"~~~\n{body}\n~~~", "Leave.", POINTS)
    assert validate_lesson(body + "\n\n> The ferry only runs on Tuesdays.", "Leave.", POINTS)
    assert validate_lesson(body, "> All students get free tickets.", POINTS)
    assert validate_lesson(body, "", POINTS)


@pytest.mark.parametrize(
    "quote,summary",
    [
        ("The lift closes at 19:25.", "It closes at 7:25 pm."),
        ("Our clock reads 18:10.", "It reads 6:10 p.m."),
        ("The reported ratio is 75 percent.", "**1.** It equals 0.75, or 75%."),
        ("The fee is 1,250.50 credits.", "Fee: 1250.5 credits."),
        ("The charge is 0.5 credits.", "The fee is .50 credits."),
        ("The class accepts four notes.", "## Step 1. Count\n\n1. Accept 4 notes."),
        ("借用时间最晚是十八点。", "请于18:00前归还。"),
        ("当天上午七点二十五分发车。", "出发时间是07:25。"),
        ("每半小时收费两元。", "计费标准是每30分钟2元。"),
        ("分界值为十二点五元。", "分界值为12.50元。"),
    ],
)
def test_equivalent_values_and_numbered_lists(quote, summary):
    assert not validate_lesson(f"> {quote}", summary, [{"quote": quote}])


@pytest.mark.parametrize(
    "quote,drift",
    [
        ("The lift closes at 19:25.", "The lift closes at 19:35."),
        ("The fee is 2.50 credits.", "The fee is 25 credits."),
        ("The measurement was -2.50.", "The measurement was 2.50."),
        ("每半小时收费两元。", "每半小时收费三元。"),
        ("最晚还车时间为十八点。", "最晚还车时间为18:30。"),
    ],
)
def test_changed_values_in_lesson_or_summary(quote, drift):
    assert validate_lesson(f"> {quote}\n\n{drift}", "Check the rule.", [{"quote": quote}])
    assert validate_lesson(f"> {quote}", drift, [{"quote": quote}])
