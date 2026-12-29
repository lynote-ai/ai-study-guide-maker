"""Deterministic arithmetic and narrowly scoped ambiguity checks. No provider needed."""

import pytest

from app.validation import questions, validate_lesson, verified_choices


def errors(source, lesson, summary="Review the calculation."):
    return validate_lesson(f"{lesson}\n\n> {source}", summary, [{"quote": source}])


@pytest.mark.parametrize(
    "source,lesson,summary",
    [
        (
            "每笔收入10个积分，消耗四个积分，固定费用42积分。",
            "每笔净贡献为10 − 4 = 6 积分。收支相抵订单量为42 ÷ 6 = 7。",
            "完成7笔即可收支相抵。",
        ),
        ("Fee is 2.5 per ride, for 3 rides.", "Total: 2.5 × 3 = 7.5.", "Total: 7.50"),
        ("Paid: 42 of 120.", "42 / 120 = 0.35 = 35%", "35 percent paid."),
        ("Stock 45. Delivered 18. Reserved 9.", "45-(18+9)=18.", "18 available."),
        ("The readings are 0.1 and 0.2.", "0.1 + 0.2 = .3", "Sum: 0.30"),
        ("Each of eight crates holds four.", "## Step 1. Count\n1. **8 * 4 = 32**", "32 total."),
        ("The levels are -2 and 7.", "Net=7 + (-2) = 5.", "5 units."),
        ("Counts of 12 and 4.", "12 / 4 = 3.", "Then 3 + 12 = 15."),
        ("45 opening, 18 sold, 9 held.", "45 (opening) – 18 (sold) – 9 (held) = 18.", "45 – 18 – 9 = 18."),
        ("最多存放7条记录。", "判断缓存是否已满（记录数 == 7）。", "记录数 == 7 时先移除。"),
        ("12 units at 30% off.", "Discount: 12 × 30% = 3.6.", "Discount: 3.6."),
    ],
)
def test_exact_derivation_unlocks_later_values(source, lesson, summary):
    assert not errors(source, lesson, summary)


@pytest.mark.parametrize(
    "lesson",
    [
        "A total of 6. Then 10 - 4 = 6.",  # A later equality cannot justify an earlier claim.
        "10 - 4 = 6. Need 7 orders.",  # Omitted step.
        "42 / 6 = 7. Then 10 - 4 = 6.",
        "10 - 4 = 7.",
        "10 - 4 = 10.",  # Bad result even if present in the source.
        "10 - 4 = 6 = 7.",
        "10 - 4 = 6. Then 42 / 6 = 8.",
        "10 - 4 = 6. Then 42 / 6 = 7. Total is 8.",
        "13 - 4 = 9.",  # The premise was never given.
        "10 / (4 - 4) = 1.",
        "10 / 4 = 2.500001.",
        "10 + 4 = 14%.",
        "10-4 = 6. The return deadline is 06:00.",
        "10-4=6. The return deadline is 18:06.",
        "10 ** 4 = 10000.",
        "10+4=1e1.",
        "1e10 - 4 = 6.",
        "10 - 4 = 6e3.",
        "count == 9.",
        "10 - 4 == 10.",
        "10 (3) - 4 = 6.",
        "10 (units) – 4 (sold) = 7.",
        "10 - 4 = -6.",
        "10 - 4 = 6 + 2.",
        "10 + 4 = 14 = .",
        "10 / = 4.",
        "10 / 4 = 2500%.",
        "10 - 4 = __import__('os').system('echo nope').",
        "10 = " + ("(" * 100 + "10" + ")" * 100),
        "10 + " + "4 - 4 + " * 14 + "4 = 14",
        "10 - 4 = " + "6" * 2000,
    ],
)
def test_invalid_or_unsupported_values_do_not_pass(lesson):
    assert errors("10 credits, 4 credits, 42 credits. Due 18:00.", lesson)


def test_original_formula_is_verbatim_not_a_generated_claim():
    quote = "The rejected calculation was 4 + 6 = 4."
    assert not errors(quote, "That calculation was rejected.")
    assert errors(quote, "4 + 6 = 4.")
    assert validate_lesson("4 + 6 = 10.", "10 credits.", [{"quote": quote}])


def example(stem):
    return {
        "stem": stem,
        "options": [
            {"id": "a", "text": "人次占比 = 50 / (80 + 60) = 50 / 140。"},
            {"id": "b", "text": "读者占比 = 35 / (80+60-20) = 35/120。"},
            {"id": "c", "text": "读者占比 = 35 / (80+60) = 35/140。"},
        ],
        "kind": "application",
        "correct_id": "a",
        "hint": "Consider both days.",
        "explanation": "There were 140 visits.",
        "point_ids": ["p1"],
    }


@pytest.mark.parametrize(
    "stem",
    [
        "汇总时区分人数和人次。以下哪项计算正确？",
        "以下哪个等式成立？",
        "Choose one. Which calculation is correct?",
        "Which of the following equations is true?",
    ],
)
def test_multiple_true_equations_are_removed_for_unscoped_calculation(stem):
    item = example(stem)
    assert not verified_choices(item)
    points = [dict(pid="p1", quote="Count visits or readers.", source_name="a", locator="1")]
    assert questions([item], points) == []


@pytest.mark.parametrize(
    "stem",
    [
        "以下哪项计算不正确？",
        "以下哪个计算正确反映人数占比？",
        "如果需要人数比例，以下哪项计算正确？",
        "Which calculation is NOT correct?",
        "Which calculation is correct for the share of visits?",
        "For this percentage, which equation is true?",
        "Which proportion represents distinct readers?",
    ],
)
def test_semantic_and_negative_questions_are_not_filtered_by_true_equalities(stem):
    assert verified_choices(example(stem))


def test_equations_must_be_exact_and_fully_numeric():
    q = example("Which equation is true?")
    q["options"] = [{"id": "a", "text": "1 + 2 = 3"}, {"id": "b", "text": "4 / 2 = 1"}]
    assert verified_choices(q)
    q["options"][1]["text"] = "4 / 2 = 2"
    assert not verified_choices(q)
    q["options"][1]["text"] = "It is false that 4 / 2 = 2."
    assert verified_choices(q)
    q["options"][1]["text"] = "1/0=2"
    assert verified_choices(q)
    assert verified_choices({})
