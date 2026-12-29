"""Bilingual numerical teaching examples and near-miss controls. All offline."""

import pytest

from app.validation import _numbers, _times, validate_lesson


def defects(source, text, summary="Review the evidence."):
    return validate_lesson(f"{text}\n\n> {source}", summary, [{"quote": source}])


@pytest.mark.parametrize("source,text,summary", [
    ("本组从下标零开始读取，当下标等于17时停止。",
     "下标为17时停止，所以读取的条数为17 - 0 = 17。", "从0开始，不包含17。"),
    ("队列中编号从一到八，共保留5条记录。",
     "编号从1到8，已移除的数量（8 - 5 = 3）由容量决定。", "共移除3条。"),
    ("当变量 i 等于 13 时停止，起点为4。",
     "当 i == 13 时停止。13 - 4 = 9。", "读到13之前。"),
    ("A queue receives 13 jobs after 17; it completes 22.",
     "Total (17 + 13 = 30), then (30 - 22 = 8).", "8 remain."),
    ("A and B cost 11 and 6. Budget 20.",
     "The balance (20 - (11 + 6) = 3) is low.", "3 remain."),
    ("Rates of 35 percent and 41 percent.",
     "41% − 35% = 6 percentage points.", "An increase of 6 percentage points."),
    ("上期资料为22%，本期为36%。",
     "36% - 22% = 14%。", "提高了14个百分点。"),
    ("An interval lasts half an hour.", "The interval lasts 30 minutes.", "0.5 hours."),
    ("Each half-hour costs six credits.", "每30分钟收费6积分。", "每半小时收费6积分。"),
    ("The visit lasts two hours.", "The visit lasts 120 minutes.", "2 hours."),
    ("窗口在下午五点半关闭，每次限两小时。",
     "17:30 - 120分钟 = 15:30。", "最晚15:30进入才可用满两小时。"),
    ("Doors open at 6:15 p.m. Sessions last twenty minutes.",
     "18:15 + 20 minutes = 18:35.", "The end is 6:35 pm."),
    ("场地开放时间为13:15到15:45，每次练习25分钟。",
     "15:45 - 13:15 = 150分钟。150 ÷ 25 = 6。", "共有6次。"),
    ("Start 8:30 am. End 10:30 am. Fee 7 per hour.",
     "10:30 - 08:30 = 2 hours.", "2 * 7 = 14."),
    ("Open 7:00 to 8:30. Two groups each have 15 minutes.",
     "2 * 15 = 30. 08:30 − 07:00 = 90 minutes. 90 - 30 = 60.",
     "60 minutes remain."),
    ("The tour ends at 21:30 after two hours.",
     "21:30 - 2 hours = 19:30. 21:30 - 19:30 = 120 minutes.", "120 minutes."),
])
def test_exact_equivalent_or_derived(source, text, summary):
    assert not defects(source, text, summary)


@pytest.mark.parametrize("source,text", [
    ("当索引等于17时停止。", "当索引等于18时停止。"),
    ("当下标等于17时停止。", "截止时间为17:00。"),
    ("最晚十七时停止。", "下标17。"),
    ("编号从一到八。", "编号从一到九。"),
    ("The size is 5.", "When count == 6, evict an item."),
    ("Inputs are 20, 11 and 6.", "The balance (20 - (11 + 6) = 6) is low."),
    ("Inputs are 20, 11 and 6.", "The balance (20 - (11 + 7) = 2) is low."),
    ("Rates of 41% and 35%.", "41% - 35% = 7 percentage points."),
    ("Rates of 41% and 35%.", "41% - 35% = 6 percentage points. Add 6 credits."),
    ("The interval is a half hour.", "The fee is 30 credits."),
    ("The interval is two hours.", "The interval is 121 minutes."),
    ("The interval is two hours.", "The fee is 120 credits."),
    ("The interval is two hours.", "The interval is 120 hours."),
    ("The capacity is 2. Closing at 19:00.", "19:00 - 2 hours = 17:00."),
    ("Doors close at 19:00 after 3 hours.", "19:00 - 2 hours = 17:00."),
    ("Times are 18:00 and 20:00, duration 2 hours.", "18:00 - 2 hours = 20:00."),
    ("Closing time 19:00 after two hours.", "17:00 starts. 19:00 - 2 hours = 17:00."),
    ("Open 13:00 to 15:00.", "12:00 - 10:00 = 120 minutes."),
    ("Open 13:00 to 15:00.", "13:00 - 15:00 = 120 minutes."),
    ("Open 13:00 to 15:00.", "15:00 - 13:00 = 120 hours."),
    ("Open 13:00 to 15:00.", "15:00 - 13:00 = 121 minutes."),
    ("Open 13:00 to 15:00.", "15:00 - 13:00 = 120 minutes. 121 items."),
    ("Open 13:00 to 15:00.", "120 minutes. 15:00 - 13:00 = 120 minutes."),
    ("Open 22:00 to 01:00.", "01:00 - 22:00 = 180 minutes."),
    ("Open 23:00. Duration 2 hours.", "23:00 + 2 hours = 01:00."),
    ("Open 09:00. Duration 2 hours.", "09:00 + 2 hours = 11:00 = 09:00."),
    ("Open 06:00.", "Open 18:00 am."),
    ("Open 09:00. Duration 2 hours.", "09:00 + 2 hours = 2."),
])
def test_unproved_value_or_time_is_rejected(source, text):
    assert defects(source, text)
    assert defects(source, "Review.", text)


def test_clock_time_and_index_are_separate_in_evidence_helpers():
    source = "下标为18时结束，集合时间为下午六点十五分。"
    assert _times(source) == {(18, 15)}
    assert _numbers(source) == {18}
