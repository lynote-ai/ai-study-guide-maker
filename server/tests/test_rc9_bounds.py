import pytest

from app.tariff_scope import inferred_rounding
from app.time_bounds import boundary_issue


ROOMS = "The east room closes at 21:00. The west room closes at 15:00. No opening times are given."
RATE = ("Each booking may last at most two hours. The room closes at 21:00. "
        "The first half hour is free. Each subsequent half hour costs 4 credits. "
        "There is no rounding rule for partial periods.")


def issue(stem, key, source=ROOMS, proof=""):
    question = dict(stem=stem, options=[dict(id="x", text=key)], correct_id="x", explanation=proof)
    return boundary_issue(question, [dict(quote=source)])


@pytest.mark.parametrize("stem,answer,expected", [
    ("A worker wants to lock the west room at 15:20. Is this allowed?", "Yes, it closes at 15:00.", "unknown_lock_policy"),
    ("The east visit is at 16:40. Which visit is permitted?", "Only the east visit is permitted.", "unknown_opening"),
    ("Suppose we arrive at 14:30. Can we enter?", "Yes, it closes later.", "unknown_opening"),
    ("Can we enter at 14:30?", "Unknown.", ""),
    ("Is the west room past closing at 16:10?", "Yes.", ""),
    ("Is a 14:10 arrival before closing?", "Yes.", ""),
    ("Can we enter the west room at 16:10?", "No, it closes earlier.", ""),
    ("Assuming both rooms are open from 13:00, which visit is allowed at 14:00?", "Both visits are allowed.", ""),
    ("Can we stay in the west room until 17:00?", "No, it closes at 15:00.", ""),
])
def test_closing_does_not_imply_permission(stem, answer, expected):
    assert issue(stem, answer) == expected


def test_explicit_locking_rule():
    assert not issue("Can staff lock the east room at 21:05?", "Yes.",
                     ROOMS + " Staff may lock the rooms after closing.")


@pytest.mark.parametrize("prompt,blocked", [
    ("The maximum booking duration is two hours. How many credits will I pay?", True),
    ("What is the maximum charge?", False),
    ("How many credits will I pay at most?", False),
    ("If I stay for the maximum duration, how much will I pay?", False),
    ("It ends at 20:00. How many credits will I pay?", False),
    ("I stay as long as allowed. How much will I pay?", False),
])
def test_booking_cap_is_not_actual_use(prompt, blocked):
    assert bool(issue("A session starting at 18:00. " + prompt, "12 credits", RATE,
                      "The maximum booking duration is two hours. Three paid units cost 12 credits.")) is blocked


@pytest.mark.parametrize("duration", ["1-hour session", "60-minute booking", "one-hour slot"])
def test_explicit_duration_in_booking_description(duration):
    stem = f"A musician books a {duration} starting at 17:45. How many credits will the session cost?"
    assert not issue(stem, "4 credits", RATE, "One hour is below the maximum booking duration.")


@pytest.mark.parametrize("claim,blocked", [
    ("For partial periods the charge applies only to complete half-hour blocks.", True),
    ("Fees only apply to whole hours, so the last ten minutes cost nothing.", True),
    ("Whether the fee applies only to whole hours is not stated.", False),
    ("If fees apply only to whole hours, the last ten minutes would be free.", False),
    ("There are three complete half-hour blocks after the free portion.", False),
])
def test_unsupported_waiver(claim, blocked):
    assert inferred_rounding(claim, RATE) is blocked
