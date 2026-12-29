"""Exercise deterministic candidates through the ordinary lesson validators."""

from copy import deepcopy

import pytest

from app.revision import _scan
from app.state_examples import worked_example


def points(*quotes):
    return [dict(pid=f"s{n}", quote=q, source_name="same", locator="same") for n, q in enumerate(quotes)]


def checked(facts, english=False):
    old = deepcopy(facts)
    draft = worked_example(facts, english)
    assert old == facts and set(draft) == {"steps", "summary_md"}
    assert all(set(step) == {"point_ids", "text"} for step in draft["steps"])
    body, failed, err = _scan(draft["steps"], draft["summary_md"], facts, english)
    assert not failed and not err
    assert all(body.count("> " + p["quote"]) == 1 for p in facts)
    return "\n".join(s["text"] for s in draft["steps"])


def jobs(done):
    return points("The queue starts with 11 older jobs.", "Then 5 new jobs join at the back.",
                  f"The worker completes {done} jobs in arrival order.", "There are no cancellations.")


@pytest.mark.parametrize("done", [0, 1, 8, 11, 12, 16])
def test_queue_groups(done):
    body = checked(jobs(done), True)
    assert f"16 − {done} = {16-done}" in body
    if done >= 11:
        assert f"5 − {done-11} = {16-done}" in body
    else:
        assert f"11 − {done} = {11-done}" in body
    assert "durations" not in body


def cache(first, last, size):
    return points(f"An empty cache holds at most {size} records.",
                  "When full, the cache removes the oldest record before each write.",
                  f"Write records {first} through {last} in order, with no other operations.")


@pytest.mark.parametrize("first,last,cap", [
    (0, 0, 1), (0, 7, 3), (1, 9, 6), (10, 23, 2), (10, 11, 2), (5, 8, 9), (1, 9999999, 200)
])
def test_cache_does_not_assume_id_is_ordinal(first, last, cap):
    body = checked(cache(first, last, cap))
    assert len(body) < 1200
    if last-first >= cap:
        assert f"{last} − {cap} = {last-cap}" in body
    else:
        assert f"from {first} through {last} remain" in body


@pytest.mark.parametrize("en", [False, True])
def test_contiguous_slides_and_language(en):
    src = points("数组以索引0作为第一个位置。", "从索引6开始依次向后访问数组。",
                 "当索引等于23时停止，停止位置不读取。", "数组共有23个元素，未给出元素的值。")
    for n, p in enumerate(src, 11):
        p["locator"] = f"slide {n}"
    text = checked(src, en)
    assert "23 − 6 = 17" in text
    assert ("unknown" if en else "没有给出") in text
    src[-1]["locator"] = "slide 16"
    assert worked_example(src, en) is None


@pytest.mark.parametrize("source", [
    [], [{}], jobs(17), jobs(4)[:-1], cache(7, 3, 4), cache(0, 3, 0),
    points("The zero-based array has 20 elements.", "Read sequentially from index 4.", "Stop before index 24."),
    jobs(5) + [dict(pid="z", quote="A job has been cancelled.", source_name="same", locator="same")],
    [*jobs(5)[:-1], dict(jobs(5)[-1], source_name="different")],
    [*jobs(5)[:-1], dict(jobs(5)[-1], pid="s1")],
])
def test_incomplete_or_inconsistent(source):
    assert worked_example(source, False) is None
