"""A log's coverage does not set an eligibility period."""
import pytest

from app.record_scope import record_issue, record_question_issue


LOG = "The activity log contains scores from the induction day only."


@pytest.mark.parametrize("claim", [
    "Only scores from the induction day, as recorded in the activity log, are considered.",
    "No other day's scores are considered.",
    "Only scores from the induction day log are considered.",
    "Any qualification decision must be based solely on the induction day's free recall score.",
    "To qualify, a learner must have a score of at least 4 out of 7 on the induction day.",
    "Scores from other days are not considered.",
    "The activity log contains scores from the induction day only, so this score is valid.",
])
def test_period_does_not_restrict_eligibility(claim):
    assert record_issue(claim, LOG) == "record_as_rule"
    assert not record_issue(claim, LOG + " Suppose only induction day scores count.")
    assert not record_issue(claim, "The scores were collected.")
    assert not record_issue("It is incorrect to say that " + claim, LOG)


@pytest.mark.parametrize("claim", [
    "Only scores from the induction day, as recorded in the activity log, are available.",
    "Only the induction day's score is available for determining qualification.",
    "Scores from other days are not recorded.",
    "No other day's scores are considered in this report.",
    "We cannot infer that no other day's scores are considered.",
    "The log does not say that scores from other days are not considered.",
    "It is not the case that only scores from the induction day log are considered.",
    "If no other day's scores are considered, is that fair?",
    "Suppose scores from other days are not considered.",
    "The learner scored 6 on the induction day and meets the 5-term minimum.",
])
def test_coverage_and_qualified_claims(claim):
    assert not record_issue(claim, LOG)


def test_different_day_is_not_a_filing_date():
    stem = "The activity log also shows a free recall score of 16 from a practice session the day before."
    assert record_question_issue(stem, "Use the lower score.", "That score is not in the log.", LOG) == "log_conflict"
    assert not record_question_issue("Suppose " + stem, "Use the higher score.", "Both are listed.", LOG)
    assert not record_question_issue("The log shows a score of 16 entered the day before.", "Yes.", "", LOG)
    assert not record_question_issue("It is incorrect to say that " + stem, "Yes.", "", LOG)
    assert record_question_issue("Suppose " + stem, "No.", "That score is not in the log.", LOG) == "log_conflict"
    assert not record_question_issue(stem, "No.", "", LOG.replace("day", "month"))


def test_untyped_log_value_cannot_replace_a_named_result():
    stem = "A learner recalls 16 terms on the free recall test but the log shows a score of 11."
    proof = "The log shows a free recall score of 11."
    assert record_question_issue(stem, "No.", proof, LOG) == "log_conflict"
    assert not record_question_issue(stem, "Yes.", "The log shows a score of 11.", LOG)
    assert not record_question_issue(stem, "Yes.", "We cannot infer that " + proof, LOG)
    assert not record_question_issue(stem, "Yes.", "It is incorrect to say that " + proof, LOG)
    assert not record_question_issue(stem.replace("a score", "a free recall score"), "Yes.", proof, LOG)
    assert not record_question_issue(stem.replace("11", "16"), "Yes.", proof.replace("11", "16"), LOG)
    assert not record_question_issue(stem + " The corrected log supersedes the test.", "No.", proof, LOG)


def test_the_key_may_add_a_false_rule_but_stem_can_supply_one():
    key = "No, scores from other days are not considered."
    assert record_question_issue("Does the student qualify?", key, "", LOG) == "record_as_rule"
    assert not record_question_issue("Use only induction day scores.", key, "", LOG)
