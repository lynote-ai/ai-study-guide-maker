"""FIFO state assertions should reject contradictions, never infer missing policy."""

from collections import deque

import pytest

from app.state_checks import state_issue

ZH = [
    "缓存初始为空，最多可存放3条记录。",
    "满载再写入时，系统先移除最早写入的那条记录。",
    "程序按序写入编号从一到5的不同记录，期间没有其他操作。",
]
EN = [
    "An empty cache holds at most 3 records.",
    "When full, the cache evicts the oldest record before each write.",
    "Write records 10 through 14 in order, with no other operations.",
]
MEMBER = "写入完成后，缓存中是否包含编号2的记录？"
OLDEST = "写入完成后，缓存中最早写入的记录编号是多少？"


def question(stem, key, explanation="", source=ZH):
    return dict(
        stem=stem, explanation=explanation, options=[dict(id="a", text=key), dict(id="b", text="其他")],
        correct_id="a", evidence=[dict(quote=s, source_name="part", locator="one") for s in source],
    )


@pytest.mark.parametrize("stem,key,expected", [
    (MEMBER, "是", "fifo_key"),
    (MEMBER, "否", ""),
    (OLDEST, "编号3", ""),
    (OLDEST, "2", "fifo_key"),
    ("写入第4条记录时，缓存中哪条记录会被移除？", "编号1的记录", ""),
    ("写入第4条记录时，缓存中哪条记录会被移除？", "编号2的记录", "fifo_key"),
    ("写入第3条记录时，缓存中哪条记录会被移除？", "记录1", "fifo_key"),
    ("缓存初始为空，最多存放3条记录。按序写入编号1到5的记录，" + MEMBER, "是", "fifo_key"),
    ("缓存初始为空，最多存放4条记录。按序写入编号1到5的记录，" + MEMBER, "是", ""),
    ("按序写入编号1到4的记录，" + MEMBER, "是", ""),
    ("假设写入了5次但期间删除了一条记录。" + MEMBER, "是", ""),
    ("写入完成后，缓存中是否不包含编号2的记录？", "是", ""),
    ("写入第6条记录时，缓存中哪条记录会被移除？", "编号2的记录", ""),
    (MEMBER, "是，如果只写入4条", ""),
])
def test_scope_and_keys(stem, key, expected):
    assert state_issue(question(stem, key)) == expected


@pytest.mark.parametrize("text,expected", [
    ("写入第4条时移除1，写入第5条时移除2。", ""),
    ("写入第5条时移除3。", "fifo_explanation"),
    ("第5条写入时，缓存中有3,4，最早是3，因此移除3。重新模拟后最早是3。", "fifo_explanation"),
    ("写入第5条时移除3？不，写入第5条时移除2。", ""),
    ("选项甲认为写入第5条时移除3，这种说法错误。", ""),
    ("假如使用另一个容量，写入第5条时移除1。", ""),
    ("“写入第5条时移除3”是错误的。", ""),
    ("写入第3条时移除1。", "fifo_explanation"),
    ("写入第20条时移除1。", ""),
])
def test_explanations(text, expected):
    assert state_issue(question(OLDEST, "3", text)) == expected


@pytest.mark.parametrize("source", [
    ZH[1:], ZH[:1] + ZH[2:], ZH[:2],
    ZH[:2] + ["程序按序写入编号从一到5的不同记录。"],
    ZH[:2] + ["程序按序写入编号从5到1的不同记录，期间没有其他操作。"],
    ZH + ["第二次改为淘汰最近写入的记录。"],
    [ZH[0], "每次写入都移除最早记录。", ZH[2]],
    ["缓存初始为空，最多可存放0条记录。", *ZH[1:]],
    ["缓存初始为空，最多可存放" + "8" * 1200 + "条记录。", *ZH[1:]],
])
def test_require_explicit_complete_uncontested_premises(source):
    assert not state_issue(question(OLDEST, "5", source=source))


def test_mixed_context():
    q = question(MEMBER, "是")
    q["evidence"][1]["locator"] = "two"
    assert not state_issue(q)


@pytest.mark.parametrize("stem,answer,explanation,expected", [
    ("Does the cache contain record 11?", "Yes", "", "fifo_key"),
    ("Does the cache contain record 12?", "Yes", "", ""),
    ("Which record is the oldest in the cache?", "Record 12", "On write 4, it evicts record 10.", ""),
    ("Which record is the oldest in the cache?", "Record 12", "On write 4, it evicts record 11.", "fifo_explanation"),
    ("Does the cache contain record 14?", "Yes", "If the starting ID differed, on write 4, it evicts 1.", ""),
    ("Does the cache contain record 14?", "Yes", "It is false that on write 5, it evicts 14.", ""),
    ("Does the cache not contain record 11?", "Yes", "", ""),
])
def test_english_distinguishes_id_from_ordinal(stem, answer, explanation, expected):
    assert state_issue(question(stem, answer, explanation, EN)) == expected


def test_capacity_boundaries_against_literal_queue():
    for size in (1, 2, 4, 9):
        for start in (0, 7):
            cache = deque(maxlen=size)
            for last in range(start, start + size + 4):
                cache.append(last)
                source = [
                    f"缓存初始为空，最多存放{size}条记录。", ZH[1],
                    f"按序写入编号从{start}到{last}的记录，期间无其他操作。",
                ]
                assert not state_issue(question(OLDEST, str(cache[0]), source=source))
                assert state_issue(question(OLDEST, str(cache[0] + 1), source=source)) == "fifo_key"
                for item in (start, last, last + 1):
                    stem = f"写入完成后，缓存中是否包含编号{item}的记录？"
                    legal, wrong = ("是", "否") if item in cache else ("否", "是")
                    assert not state_issue(question(stem, legal, source=source))
                    assert state_issue(question(stem, wrong, source=source)) == "fifo_key"
