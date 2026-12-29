import pytest

from app import practice


@pytest.mark.parametrize("stem, hint, key, should_change", [
    ("数组下标从4到10，片段长度是多少？", "实际读到9，长度为6。", "6", True),
    ("数组下标从4到10，片段长度是多少？", "如果长度为6，测试起点。", "6", False),
    ("数组下标从4到10，片段长度是多少？", "起始下标为6。", "6", False),
    ("数组下标从4到10，片段长度是多少？", "参考数组的长度是16。", "6", False),
    ("数组下标从4到10，片段长度是多少？", "假设数组长度是6。", "6", False),
    ("缓存最早的编号是多少？", "写入完成后最早记录是9。", "9", True),
    ("缓存最早的编号是多少？", "写入完成后最早记录是9吗？", "9", False),
    ("What is the slice length?", "The final length is 6.", "6", True),
    ("What is the slice length?", "Check whether the length is 6.", "6", False),
    ("Which cache entry is oldest?", "The oldest entry is 6.", "6", True),
    ("Which cache entry is oldest?", "What if the oldest entry is 6?", "6", False),
    ("What is the distance?", "The index length is 6.", "6", False),
])
def test_method_hint_never_changes_the_answer(stem, hint, key, should_change):
    q = dict(stem=stem, explanation="Trace the rule.", hint=hint, kind="application", correct_id="b",
             options=[dict(id="a",text="2"), dict(id="b",text=key)],
             evidence=[dict(quote="The rules.", source_name="a",locator="s1")])
    revised = practice.prepare_candidate(q, [])
    assert (revised["hint"] != hint) == should_change
    if should_change:
        assert key not in revised["hint"]
    assert dict(revised, hint=hint) == q
