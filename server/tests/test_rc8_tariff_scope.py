import pytest

from app.tariff_scope import inferred_rounding


SILENT = "Each hour costs four credits. The tariff gives no rounding rule for partial periods."
SILENT_ZH = "每小时四元，未规定不足一小时怎么办。"


@pytest.mark.parametrize("claim", [
    "If the session ends partway through an hour, you only pay for complete hours.",
    "Charge only for complete half-hours after the free portion.",
    "For a partial interval, the cost is calculated based on the exact number of units.",
    "We must treat partial blocks as exact fractions of an hour.",
    "A partial block incurs the full charge.",
    "Partial units are billed in full.",
    "A fractional period is billed as a whole hour.",
    "When a partial unit remains, round up.",
    "There is no rounding rule, so round down.",
    "There is no rounding rule, so count only complete hours for billing.",
    "Partial intervals are prorated.",
    "The amount is unknown. Bill only whole periods.",
    "若时长不足一小时，就按比例收费。",
    "零头一律向上取整。",
    "不足半小时按半小时计费。",
    "每次只按完整小时收费。",
])
def test_no_policy_inferred_from_missing_rule(claim):
    assert inferred_rounding(claim, SILENT if claim.isascii() else SILENT_ZH)


@pytest.mark.parametrize("claim", [
    "The tariff gives no rounding rule for partial periods.",
    "The tariff does not tell us whether partial periods are prorated.",
    "Do not assume you only pay for complete hours.",
    "If partial hours are rounded up, the bill would be higher.",
    "Assuming we charge only for complete hours, a remainder would cost nothing.",
    "Should we round down a partial period?",
    "A partial interval might be billed as a whole hour, but the fee is unknown.",
    "For a partial hour, rounding up is unsupported.",
    "Option C assumes partial intervals are prorated, which is not stated.",
    "Choice D assumes a partial hour is charged as a whole hour, but there is no rounding policy.",
    "The first hour is free. Charge only for the two complete hours remaining.",
    "No partial periods remain. Count only complete half-hour blocks for charging.",
    "There is no partial hour in this example, so pay only for complete hours.",
    "The exact cost is 8 credits for two complete periods. No rounding is needed.",
    "未规定零头如何收费，无法断定是否向上取整。",
    "如果零头按比例计价，则需先确定每分钟的费用。",
    "零头按比例收费的说法没有依据。",
    "有两个完整小时，收费八元。",
])
def test_uncertainty_hypotheses_and_exact_periods(claim):
    assert not inferred_rounding(claim, SILENT if claim.isascii() else SILENT_ZH)


def test_only_a_missing_policy_activates_check():
    claim = "Partial units are prorated."
    assert not inferred_rounding(claim, "")
    assert not inferred_rounding(claim, "No fee information is available.")
    assert not inferred_rounding(claim, SILENT + " " + claim)


def test_question_can_supply_a_hypothetical_policy_but_not_just_a_duration():
    claim = "Partial hours are billed in full."
    assert not inferred_rounding(claim, SILENT + " Assume partial hours are billed in full.")
    assert not inferred_rounding(claim, SILENT + " If partial hours are billed in full, how much do we owe?")
    assert inferred_rounding(claim, SILENT + " If we stay for 70 minutes, are partial hours billed in full?")
