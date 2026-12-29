from copy import deepcopy

import pytest

from app.cost_checks import cost_issue, lesson_cost_issue


RACK = ("Each shelf has eight slots. A rack contains several shelves.\n"
        "Each rack reserves two slots for inspection.")
WORKSHOP = "每排有九个工位。一个车间有很多排。每个车间预留两个工位。"
EXPENSE = "The unit cost includes shipping."
EXPENSE_ZH = "单件成本已经包含运费。"


@pytest.mark.parametrize("evidence, bad", [
    (RACK, "Each shelf supplies 8 - 2 = 6 slots."),
    ("Each module provides six ports in one panel. In each panel two ports are reserved.",
     "Each module supplies 6 - 2 = 4 usable ports."),
    (RACK, "The net capacity per shelf is 8 − 2 = 6."),
    (RACK + " No shelf can leave its rack.", "Each shelf holds 8 - 2 usable slots."),
    (WORKSHOP, "每排可用工位为９－２＝７个。"),
    (EXPENSE, "Subtract the unit costs and then subtract shipping."),
    (EXPENSE, "Profit = receipts - total costs - shipping."),
    (EXPENSE, "Deduct shipping again."),
    (EXPENSE_ZH, "先扣除总成本，再减去运费。"),
    (EXPENSE_ZH, "扣掉单件成本后，还要扣除运费。"),
])
def test_repeated_deductions(evidence, bad):
    assert lesson_cost_issue(bad, evidence)
    q = {"hint": "Trace the units.", "explanation": bad, "stem": "What remains?"}
    original = deepcopy(q)
    assert cost_issue(q, evidence)
    assert cost_issue(dict(q, hint=bad, explanation=""), evidence)
    assert q == original


@pytest.mark.parametrize("evidence, good", [
    (RACK, "Each shelf supplies 8 slots. Three shelves give 3 × 8 − 2 = 22 slots in total."),
    (RACK, "Each shelf holds 8 slots, so the rack has 3 × 8 - 2 = 22 left."),
    (RACK, "Each shelf supplies 8 - 2 = 6 slots is incorrect."),
    (RACK, "Do not compute 8 - 2 for each shelf."),
    (RACK, "There are 8 - 2 positions available."),
    (RACK, "Each shelf has 8 - 2.5 empty slots."),
    (RACK.replace("Each rack reserves", "Each shelf reserves"), "Each shelf has 8 - 2 usable slots."),
    (RACK.replace("several shelves", "one shelf"), "Each shelf has 8 - 2 available slots."),
    (RACK.replace("two", "three"), "Each shelf has 8 - 2 available slots."),
    (RACK.replace("A rack contains several shelves.", ""), "Each shelf has 8 - 2 usable slots."),
    (WORKSHOP, "每排有9个工位，整个车间只扣除2个，因此3×9-2=25。"),
    (WORKSHOP, "不能将每排可用工位数算成9-2。"),
    (EXPENSE, "Deduct the unit costs and subtract rent."),
    (EXPENSE, "Don't deduct shipping again."),
    (EXPENSE, "Deduct the materials cost then subtract shipping."),
    (EXPENSE, "The value per-unit cost - shipping excludes delivery."),
    (EXPENSE, "Subtract unit cost, then subtract tax from shipping."),
    ("Raw materials cost includes shipping.", "Profit = revenue - unit cost - shipping."),
    (EXPENSE_ZH, "扣除原材料成本后，再扣除包装费。"),
    (EXPENSE, "Subtract shipping from the unit cost to recover manufacturing cost."),
    (EXPENSE.replace("includes", "excludes"), "Deduct shipping again."),
    (EXPENSE_ZH, "扣除总成本后不要再减去运费。"),
    (EXPENSE_ZH, "扣除成本，再减去租金。"),
    ("每件成本未含运费。", "扣除成本，再减去运费。"),
    ("", "Deduct shipping again."),
])
def test_avoid_guessing_omitted_or_changed_conditions(evidence, good):
    assert lesson_cost_issue(good, evidence) == ""


def test_ignore_wrong_options_and_explicit_counterfactuals():
    bad = "Deduct shipping again."
    assert not cost_issue({"options": [{"text": bad}], "hint": "Check charges."}, EXPENSE)
    assert not cost_issue({"stem": "Assume freight is billed twice.", "explanation": bad}, EXPENSE)
