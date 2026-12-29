"""Verify calculations under changed wording and adversarial variants."""

import pytest

from app.validation import validate_lesson


def issues(source, text, summary="Review.", *, slides=False):
    points = [
        dict(quote=quote, source_name="one", locator=f"slide {i}" if slides else "same")
        for i, quote in enumerate(source, 1)
    ]
    body = text + "\n\n" + "\n\n".join("> " + q for q in source)
    return validate_lesson(body, summary, points)


@pytest.mark.parametrize("text,bad", [
    ("18减去5，等于13。", "18减去5，等于18。"),
    ("18乘以5等于90。", "18乘以6等于108。"),
    ("18除以5等于3.6。", "18除以5等于3.5。"),
    ("18加上5，等于23。", "18加上5，等于5。"),
    ("Result (since 18 − 5 = 13).", "Result (since 18 − 5 = 5)."),
])
def test_spoken_equations(text, bad):
    source = ["18 credits and 5 credits."]
    assert not issues(source, text)
    assert issues(source, bad)


def test_spoken_equation_in_reading_order():
    source = ["18, 5 and 78."]
    assert not issues(source, "18减去5等于13。\n78÷13=6。")
    assert issues(source, "78÷13=6。\n18减去5等于13。")


def test_slice_inclusive_range():
    source = ["数组以索引0作为第一个位置。", "从索引6开始依次向后访问数组。",
              "当索引等于23时停止，停止位置不读取。", "数组共有40个元素。"]
    valid = "读取的索引范围为从6到22（包含两端）。"
    assert not issues(source, valid, "访问的索引范围是 [起始索引, 停止索引 - 1]。")
    assert issues(source, valid.replace("22", "21"))
    assert issues(source, valid, "需要22件。")


def test_adjacent_slides_share_only_closed_job_sequence():
    source = ["The queue starts with 15 older jobs.", "Then 8 new jobs join at the back.",
              "The worker completes 18 jobs in arrival order.", "There are no cancellations."]
    s = "The next 3 completions remove the first 3 of the 8 new jobs."
    assert not issues(source, s, slides=True)
    assert issues(source, s.replace("3", "4"), slides=True)
    assert issues(source, s, "The remaining jobs are the last 6 that joined.", slides=True)
    assert issues(source + ["More jobs arrived."], s, slides=True)


def test_duration_periods_and_expense():
    source = ["A booking lasts two hours. Each half hour costs 9 credits."]
    text = "2 hours - 0.5 hours = 1.5 hours. That is 3 half-hour periods. 3 × 9 = 27 credits."
    assert not issues(source, text)
    assert issues(source, text.replace("1.5", "1.4"))
    assert issues(source, text.replace("3 half", "2 half"))
    assert issues(source, text.replace("27", "18"))
    assert issues(["Two people have 9 credits each."], text)


def test_date_range_requires_ordered_notice():
    source = ["旧票价为6元。", "在2028年七月3日贴出告示，将票价改为12元。",
              "告示规定新票价从同年七月25日当天开始执行，在此之前一律沿用旧价。"]
    claim = "七月3日至七月24日期间，应适用旧票价6元。"
    assert not issues(source, claim, slides=True)
    assert issues(source, claim.replace("24", "23"), slides=True)
    assert issues(source[::-1], claim, slides=True)
