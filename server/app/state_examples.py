"""Bounded worked examples for fully specified, independently checked states.

This builds a candidate for review. The caller still validates the steps,
attaches original passages and holds the result for semantic approval.
"""

from __future__ import annotations

import re

from .state_checks import Jobs, Slice, _Cache, lesson_case


def _slice(case: Slice, en: bool, missing: bool) -> tuple[list[str], str]:
    a, b, size = case.start, case.stop, case.size
    count = b - a
    equation = f"{b} − {a} = {count}"
    if en:
        steps = [
            f"The array has {size} elements and uses zero-based indices. Start reading at index {a} "
            f"and move forward one element at a time. Stop before reading index {b}.",
            f"Count the positions from the start up to the excluded stop.\n{equation}\n"
            f"The slice contains {count} " + ("element." if count == 1 else "elements."),
            "Check the boundary against the array size. The stop may equal the size because "
            "the program never reads the stop position.",
        ]
        if missing:
            steps[-1] += " The element values are unknown, but counting positions does not require them."
        return steps, "Subtract the first index read from the exclusive stop to count a contiguous slice."
    steps = [
        f"数组共有{size}个元素，下标从零开始。程序从下标{a}开始依次向后访问，在下标{b}处停下，不读取停止位置。",
        f"起点计入，终点不计入，因此用停止下标减去起始下标。\n{equation}\n这段共读取{count}个元素。",
        "核对数组边界。停止位置不读取，所以停止下标允许等于数组长度。",
    ]
    if missing:
        steps[-1] += "材料没有给出元素的值，计数只需知道位置。"
    return steps, "连续读取时，用第一个不读取的位置减去第一个读取的位置，得到片段长度。"


def _jobs(case: Jobs, no_times: bool) -> tuple[list[str], str]:
    old, new, done = case.older, case.added, case.done
    total = old + new
    left = total - done
    steps = [
        f"The queue starts with {old} older jobs. Another {new} join at the back. "
        f"The worker finishes {done} jobs in arrival order, with no cancellations.",
        f"Count both groups before subtracting completions.\n{old} + {new} = {total}\n"
        f"{total} − {done} = {left}\nThis leaves {left} in the queue.",
    ]
    if done >= old:
        served = done - old
        steps.append(
            f"The older group is exhausted first. Subtract its size to count completions from the new group.\n"
            f"{done} − {old} = {served}\nNow subtract those completions from the new arrivals.\n"
            f"{new} − {served} = {left}\nEvery remaining job belongs to the new group."
        )
    else:
        steps.append(
            f"No new arrivals have been completed. Find the number of older jobs not yet completed.\n"
            f"{old} − {done} = {old-done}\nThe entire new group is still behind them."
        )
    if no_times:
        steps.append("The record gives no job durations. Completion counts tell us the queue size, "
                     "but they do not tell us elapsed time.")
    return steps, ("Subtract completions from the combined queue. Use arrival order to decide "
                   "which group each completion came from.")


def _cache(case: _Cache, en: bool, logged: bool) -> tuple[list[str], str]:
    first, last, cap = case.first, case.last, case.capacity
    overflow = last - first >= cap
    if en:
        steps = [
            f"The empty cache has a record limit of {cap}. Write each ID from {first} through {last} "
            "in increasing order. No other operations interrupt this run.",
            "An incoming record takes a free slot until the cache fills. Each later write "
            "removes the earliest remaining record before inserting the new one.",
        ]
        rule = "With consecutive writes and oldest-first removal, keep the newest records up to capacity."
    else:
        steps = [
            f"缓存初始为空，最多容纳{cap}条记录。按编号从{first}到{last}依次写入，期间没有其他操作。",
            "有空位就直接写入。满载后每次先移除当前最早写入的记录，再放入新记录。",
        ]
        rule = "连续写入且满载时先移除最早记录，最后保留容量范围内最近写入的记录。"

    # The distance from the first ID to the last avoids assuming that
    # IDs are write ordinals. No list is materialised for large ranges.
    distance = f"{last} − {first} = {last-first}"
    if overflow:
        cutoff = case.oldest - 1
        equation = f"{last} − {cap} = {cutoff}"
        steps.append(
            f"Count the writes after the initial record.\n{distance}\n"
            "That many later writes are enough to fill every slot. Each ID is removed when "
            "the incoming ID exceeds it by the capacity. Find the last ID removed.\n"
            f"{equation}\nThe remaining IDs run from just after {cutoff} through {last} inclusive."
            if en else
            f"先算首条记录之后又写入了多少条。\n{distance}\n"
            "后续写入的条数已达到容量。编号连续，每次被移除的编号都比新写入的编号小一个容量。"
            f"最后被移除的编号为\n{equation}\n留下的是大于{cutoff}且不超过{last}的全部编号。"
        )
        if first == 1:
            steps.append(
                f"Add one to the last ID removed to find the oldest ID still present.\n{cutoff} + 1 = {case.oldest}"
                if en else
                f"最后移除的编号再加一，就得到留在缓存中的最早编号。\n{cutoff} + 1 = {case.oldest}"
            )
    else:
        steps.append(
            f"Count the writes after the first record.\n{distance}\n"
            f"This is below capacity, so even the first record stays. All IDs from {first} through {last} remain."
            if en else
            f"计算首条记录之后又写入了多少条。\n{distance}\n"
            f"后续写入条数小于容量，首条记录还在，编号从{first}到{last}的记录全部保留。"
        )
    if logged:
        steps.append(
            "The log lists IDs and write order. Without record sizes, the total storage in bytes is unknown."
            if en else "日志只列出记录编号和写入先后，缺少每条记录的大小，无法据此求出占用的字节数。"
        )
    return steps, rule


def worked_example(points: list[dict], english: bool) -> dict | None:
    """Return no fallback outside a single closed, internally consistent problem."""
    if not isinstance(points, list) or not 1 <= len(points) <= 6:
        return None
    for p in points:
        if (not isinstance(p, dict)
                or any(not isinstance(p.get(k), str) or not p[k].strip() for k in ("pid", "quote"))
                or any(not isinstance(p.get(k, ""), str) for k in ("source_name", "locator"))
                or len(p["quote"]) > 2000):
            return None
    ids = [p["pid"] for p in points]
    if len(set(ids)) != len(ids):
        return None
    case = lesson_case(points, for_example=True)
    source = " ".join(p["quote"] for p in points)
    en = english or not re.search(r"[\u3400-\u9fff]", source)
    if isinstance(case, Jobs):
        body, summary = _jobs(case, "durations" in source.casefold())
    elif isinstance(case, Slice):
        body, summary = _slice(case, en, "未给出元素的值" in source)
    elif isinstance(case, _Cache):
        body, summary = _cache(case, en, "日志" in source)
    else:
        return None
    return {"steps": [{"text": line, "point_ids": ids.copy()} for line in body], "summary_md": summary}
