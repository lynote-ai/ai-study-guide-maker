"""Bilingual counterexamples for numerical notation and safe repair locations."""

import pytest

from app.validation import validate_lesson


def errors(source, prose, summary="Review the rule.", *, diagnostics=None):
    return validate_lesson(
        f"{prose}\n\n> {source}", summary, [{"quote": source}], diagnostics=diagnostics
    )


# Each row changes only the assertion. Do not whitelist every number in an
# equation, or allow a similar-looking time and an array index to prove each other.
PAIRS = [
    ("18 passed out of 24.", "18 / 24 × 100% = 75%.", "18 / 24 × 100% = 76%."),
    ("18 passed out of 24.", "18 / 24 × 100% = 0.75 = 75%.", "18 / 24 × 100 = 75%."),
    ("18 passed out of 24.", "18 / 24 = 3/4.", "18 / 24 = 3/5."),
    ("The readings were 7 and 21.", "7/21 = 1 / 3.", "7/21 = 1 / 0."),
    ("The price is 1,350 for 3 packs.", "1,350 / 3 = 450.", "1,350 / 3 = 45."),
    ("原价12,300元，降价2,000元。", "12,300 - 2,000 = 10,300。", "12,300 - 2,000 = 10,200。"),
    ("共计11人，2人未出席。", "11 - 2 = 9（出席人数）。", "11 - 2 = 8（出席人数）。"),
    ("Rates of 24% and 30%.", "30 % - 24 % = 6 percentage points (gap).",
     "30 % - 24 % = 6 percent (gap). The gap is 6 credits."),
    ("Rates of 24% and 30%.", "(30% - 24%) / 24% = 1/4 = 25%.",
     "(30% - 24%) / 24% = 1/4 = 20%."),
    ("上期比率为18%，本期为24%。", "(24% - 18%) / 18% = 1/3。", "(24% - 18%) / 18% = 1/2。"),
    ("Of 27 people, 9 voted.", "9 / 27 = 1/3 (turnout).", "9 / 27 = 1/3 (2 more voted)."),
    ("The start index is 1, stop index 12.", "Read data[1:12].", "Read data[1:13]."),
    ("从下标1开始，停止下标为12，步长2。", "使用arr[1:12:2]。", "使用arr[1:12:3]。"),
    ("Values run from 1 through 12.", "Use 1..12.", "Use 1..13."),
    ("处理编号从一到七。", "记录编号为1…7。", "记录编号为1…6。"),
    ("The iteration starts at 1 and stops before 200.", "Use range(1,200).", "Use range(1,201)."),
    ("Read items[1:12].", "Start at index 1 and stop before index 12.", "The gate opens at 01:12."),
    ("The alarm rings at 01:12.", "时间为01:12。", "Use arr[1:12]."),
    ("The sequence is range(1,200).", "The first element is 1.", "It has 1200 entries."),
    ("The total is 1,200.", "The total is 1200.", "Use range(1,200)."),
]


@pytest.mark.parametrize("source,valid,invalid", PAIRS)
def test_paired_representations(source, valid, invalid):
    assert not errors(source, valid)
    assert errors(source, invalid)
    assert errors(source, "Review.", invalid)


@pytest.mark.parametrize("prose", [
    "18 / 24 × 100% = 75%. The sample has 100 votes.",
    "18 / 24 × 100% = 75%. The sample has 1 vote.",
    "18 / 24 = 3/4. There were 4 groups.",
    "18 / 24 = 3/4. There were 3 groups.",
    "18 / 24 = 3/4 = 0.70.",
    "18 / 24 = 3/4 = 75%. There were 75 replies.",
    "18 / 24 = 3/4 + 0.",
    "18 / 24 = 3/4 (ratio) = 2.",
    "18 / 24 = 75% (label) + 1.",
    "18 / 24 = 75% (24).",
    "18 / 24 × 99% = 75%.",
    "18 / 24 × 100% = 75%. 1 + 24 = 25.",
])
def test_conversions_do_not_unlock_other_claims(prose):
    assert errors("Of 24, 18 passed.", prose)


@pytest.mark.parametrize("bad,code", [
    ("The total is 99.", "unproved_value"),
    ("90 + 9 = 99.", "unproved_operand"),
    ("8 + 3 = 99.", "wrong_result"),
    ("8 + 3 = .", "invalid_equation"),
    ("Arrive at 09:00.", "clock_mismatch"),
])
def test_diagnostics_use_original_markdown_lines_without_content(bad, code):
    quote = "Private record with 8 and 3."
    points = [{"quote": quote, "source_name": "secret"}]
    body = "Intro\n\n> " + quote + "\n\n8 + 3 = 11.\n\n" + bad
    details = []
    issues = validate_lesson(body, "Use 11.\r\n" + bad, points, diagnostics=details)
    assert issues == validate_lesson(body, "Use 11.\r\n" + bad, points)
    assert details == [
        {"field": "lesson", "line": 7, "code": code},
        {"field": "summary", "line": 2, "code": code},
    ]


def test_atomic_failure_does_not_approve_derived_values_for_later_lines():
    details = []
    assert errors("8 and 3.", "8 + 3 = 11. 8 - 3 = 99.\nUse 11.", "Total 11.", diagnostics=details)
    assert [d["code"] for d in details] == ["wrong_result", "unproved_value", "unproved_value"]


def test_failed_line_does_not_approve_a_new_time():
    details = []
    assert errors("Starts at 10:00 for 2 hours.", "10:00 + 2 hours = 12:00. Pay 999.",
                  "End 12:00.", diagnostics=details)
    assert details == [{"field": "lesson", "line": 1, "code": "unproved_value"},
                       {"field": "summary", "line": 1, "code": "clock_mismatch"}]


def test_verified_duration_and_equation_are_kept_across_fields():
    details = []
    assert not errors("From 14:00 to 16:30, groups of 25 minutes.",
                      "16:30 - 14:00 = 150 minutes.\n150 / 25 = 6.", "Allow 6 groups.", diagnostics=details)
    assert not details


def test_later_valid_step_cannot_retroactively_approve_an_earlier_claim():
    details = []
    assert errors("18 passed out of 24.", "The result was 75%.\n18 / 24 × 100% = 75%.",
                  "75% passed.", diagnostics=details)
    assert details == [{"field": "lesson", "line": 1, "code": "unproved_value"}]
