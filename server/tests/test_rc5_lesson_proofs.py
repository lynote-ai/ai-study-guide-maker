"""Local prose proofs verify a whole claim and cannot authorize other claims."""

import pytest

from app.validation import validate_lesson


def errors(source, text, summary="Review.", *, split=False):
    points = [
        dict(quote=s, source_name="notes", locator="other" if split and i == 0 else "same")
        for i, s in enumerate(source)
    ]
    body = text + "\n\n" + "\n\n".join("> " + s for s in source)
    return validate_lesson(body, summary, points)


CACHE = ["缓存初始为空，最多容纳4条记录。", "满载再写入时，先淘汰最早写入的记录。", "按顺序写入编号1至8的记录，期间无其他操作。"]
QUEUE = ["The queue starts with 15 older jobs.", "8 new jobs join at the back.",
         "The worker completes 18 jobs in arrival order.", "There are no cancellations."]
ARRAY = ["数组以索引0作为第一个位置。", "从索引5开始依次向后访问数组。", "当索引等于20时停止，停止位置不读取。", "数组共有34个元素。"]
STOCK = ["Opening stock was 55 cartons.", "We shipped 13 cartons before noon.",
         "Of the remaining cartons, 11 were reserved and unavailable for new orders.",
         "No other stock moved before noon."]
NOTICE = ["旧票价为3元。", "在2024年二月8日贴出告示，将票价改为9元。",
          "告示规定新票价从同年二月29日当天开始执行，在此之前一律沿用旧价。"]
MEASURE = ["水表每小时记录一次读数，单位为升。", "三个时点中，第一个时点为零升，第二个时点为26升。",
           "第三个时点没有读数。", "均值只按实际有读数的时点计算。"]
CASES = [
    (CACHE, "写入第6条记录时，移除最早写入的记录（编号2），缓存变为{3,4,5,6}。", "3,4,5,6", "3,4,6,5"),
    (CACHE, "写入第6条（编号6）时，先移除最早写入的记录（编号2），再写入编号6。", "编号2", "编号4"),
    (CACHE, "最终缓存中的记录编号为：5,6,7,8。", "5,6", "4,6"),
    (CACHE, "写入第7条时，最早的是第3条，被移除。", "第3条", "第4条"),
    (QUEUE, "The remaining 3 completed jobs come from the new jobs, leaving 5 new jobs in the queue.", "5 new", "6 new"),
    (ARRAY, "最后一个被读取的下标是19。", "19", "17"),
    (ARRAY, "从下标5开始到下标19结束（包含两端），长度为19 - 5 + 1 = 15。", "15", "16"),
    (STOCK, "Subtract the 13 cartons shipped before noon, leaving 42 cartons.", "42", "41"),
    (NOTICE, "在二月8日至二月28日期间，适用旧票价3元。", "28", "27"),
    (NOTICE, "在公告日至执行日前一天适用旧票价3元。", "前一天", "后一天"),
    (MEASURE, "小时均值 = (0 + 26) ÷ 2 = 13升。", "13", "14"),
]


@pytest.mark.parametrize("source,claim,token,bad", CASES)
def test_check_claim_in_place(source, claim, token, bad):
    assert not errors(source, claim, claim)
    assert errors(source, claim.replace(token, bad))
    assert errors(source, claim, claim.replace(token, bad))
    assert errors(source, claim, split=True)
    assert errors([*source, "A correction overrides these facts."], claim)


@pytest.mark.parametrize("text", ["5,6,7", "5,6,7,7", "5,6,7,8,9", "5,6,7,4", "4,4,4,4"])
def test_snapshot_checks_every_id_even_known_literals(text):
    assert errors(CACHE, f"最终缓存中的记录编号为：{text}。")


@pytest.mark.parametrize("claim", [
    "已完成7/13 ≈ 53.84%。",
    "7/13 ≈ 53.85%。已完成53.85%。",
    "7/13 ≈ 53.85%。13 × 53.85% = 7。",
    "7/13 ≈ 53.85% = 53.85%。",
    "7/13 = 53.85%。",
    "7/14 ≈ 50.00%。",
    "7/13 ≈ 0.5385。",
    "7/13 ≈ 53.85% + 7。",
])
def test_rounding_never_serves_as_a_premise(claim):
    assert errors(["7 of 13."], claim)


def test_explicit_rounded_percentage_can_follow_exact_result():
    assert not errors(["6 and 13."], "13 - 6 = 7. Share: 7/13 ≈ 53.85%.")
    assert errors(["6 and 13."], "Share: 7/13 ≈ 53.85%. 13 - 6 = 7.")


def test_date_and_physical_units_respect_evidence():
    claim = "在二月8日至二月28日期间，适用旧票价3元。"
    assert errors([s.replace("2024", "2023") for s in NOTICE], claim)
    assert errors(NOTICE, claim.replace("3元", "9元"))
    assert errors(MEASURE, "均值=(0+26)/2=13升。", "有13位参与者。")
    assert errors(MEASURE, "均值=(0+26)/2=13米。")
    assert errors(STOCK, "Subtract the 13 crates shipped before noon, leaving 42 cartons.")


def test_fact_positions_are_not_calculation_operands():
    source = ["5 learners.", "8 learners."]
    assert not errors(source, "根据事实1和事实2，5 + 8 = 13。")
    assert errors(source, "根据事实1和事实2，2 × 8 = 16。")
    assert errors(source, "根据事实3，5 + 8 = 13。")
