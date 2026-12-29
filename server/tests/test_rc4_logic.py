"""Prove only the specific ranges and transitions entailed by the local source."""
from collections import deque

import pytest

from app.validation import validate_lesson


def issues(quotes, prose, summary="Review.", *, split=False):
    points = [
        dict(quote=q, source_name="lesson", locator="another" if split and not i else "here")
        for i, q in enumerate(quotes)
    ]
    lesson = prose + "\n\n" + "\n\n".join("> " + q for q in quotes)
    return validate_lesson(lesson, summary, points)


ARRAY = [
    "数组以索引0作为第一个位置。",
    "从索引6开始依次向后访问数组。",
    "当索引等于23时停止，停止位置不读取。",
    "数组共有40个元素。",
]
EN = [
    "The zero-based array contains 40 elements.",
    "Read sequentially from index 6.",
    "Stop before reading index 23.",
]
JOBS = [
    "The queue starts with 17 older jobs.", "5 new jobs join at the back.",
    "The worker completes 19 jobs in arrival order.", "There are no cancellations.",
]
CACHE = [
    "缓存初始为空，最多容纳4条记录。",
    "满载再写入时，先淘汰最早写入的记录。",
    "按顺序写入编号1至8的记录，期间无其他操作。",
]


@pytest.mark.parametrize("source,good,bad", [
    (ARRAY, "从索引6至索引22，共17个元素。", "从索引6至索引23，共17个元素。"),
    (ARRAY, "从下标6到下标22，共17个元素（22-6+1=17）。", "从下标6到下标22，共17个元素（22-6+1=19）。"),
    (EN, "Read indices 6 through 22, 17 elements in total.", "Read indices 6 through 23, 17 elements in total."),
    (EN, "The slice has 17 elements.", "The slice has 18 elements."),
    (JOBS, "5 new jobs join, making 22 jobs total.", "5 new jobs join, making 21 jobs total."),
    (JOBS, "The worker completes 2 of the 5 new jobs.", "The worker completes 3 of the 5 new jobs."),
    (JOBS, "The remaining queue has 3 new jobs.", "The remaining queue has 2 new jobs."),
    (CACHE, "写入第6条时，先淘汰第2条。", "写入第6条时，先淘汰第3条。"),
    (CACHE, "第5条写入时，第1条被移除。", "第5条写入时，第4条被移除。"),
    (CACHE, "最终保留第5至第8条记录，共4条。", "最终保留第6至第8条记录，共4条。"),
])
def test_specific_statement_only(source, good, bad):
    assert not issues(source, good, good)
    assert issues(source, good, bad)
    assert issues(source, bad)
    assert issues(source, good, split=True)
    assert issues(source[:-1], good)
    assert issues([*source, "A second operation interrupts this run."], good)


@pytest.mark.parametrize("source,good,unsupported", [
    (ARRAY, "从索引6至索引22，共17个元素。", "另付17元。"),
    (ARRAY, "从下标6到下标22，共17个元素（22-6+1=17）。", "22-6+1=17"),
    (EN, "The slice has 17 elements.", "17 + 6 = 23."),
    (JOBS, "3 new jobs remain.", "There are 3 managers."),
    (CACHE, "第7条写入时移除第3条。", "需要3台设备。"),
])
def test_no_free_quantities_on_same_line_or_later(source, good, unsupported):
    assert not issues(source, good)
    assert issues(source, good + " " + unsupported)
    assert issues(source, good + "\n" + unsupported)
    assert issues(source, good, unsupported)


@pytest.mark.parametrize("source,claim", [
    (EN[:-1] + ["Stop after reading index 23."], "The slice contains 17 elements."),
    (ARRAY[:-1] + ["数组共有10个元素。"], "片段长度是17个元素。"),
    (JOBS[:2] + ["The worker completes 13 jobs in arrival order.", JOBS[3]], "5 new jobs join, making 22 total."),
    (JOBS[:2] + ["The worker completes 23 jobs in arrival order.", JOBS[3]], "5 new jobs join, making 22 total."),
    (CACHE[:2] + ["按顺序写入编号3至8的记录，期间无其他操作。"], "写入第6条时移除第2条。"),
    (CACHE, "如果容量改变，写入第6条时移除第2条。"),
    (CACHE, "写入第5条时，移除最早写入的记录（即编号1），然后写入编号8。"),
    (CACHE, "写入第4条时移除第1条。"),
    (CACHE, "写入第9条时移除第5条。"),
])
def test_no_assumptions_outside_closed_case(source, claim):
    assert issues(source, claim)


def test_prose_checks_cannot_mask_a_wrong_or_incomplete_equation():
    assert not issues(JOBS, "19 - 17 = 2. 5 - 2 = 3 new jobs remain.")
    assert issues(JOBS, "19 - 17 = 3 new jobs remain.")
    assert issues(JOBS, "5 - 2 = 3 new jobs remain.")


def test_fifo_transitions_against_literal_simulation():
    for capacity in (1, 3, 10):
        quotes = [f"缓存初始为空，最多容纳{capacity}条记录。", CACHE[1],
                  "按顺序写入编号1到15的记录，期间无其他操作。"]
        cache = deque(maxlen=capacity)
        for ordinal in range(1, 16):
            if len(cache) == capacity:
                assert not issues(quotes, f"写入第{ordinal}条时移除第{cache[0]}条。")
                assert issues(quotes, f"写入第{ordinal}条时移除第{ordinal}条。")
            cache.append(ordinal)
