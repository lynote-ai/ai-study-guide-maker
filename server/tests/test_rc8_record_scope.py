"""Log coverage is neither an attendance claim nor an eligibility policy."""
import pytest

from app.record_scope import record_issue


SCORES = ("The next task requires at least 6 terms on a free recall test. "
          "The workshop log contains scores from the training day only.")
ABSENT = "The organizer recorded no test results for the nonattendees."


@pytest.mark.parametrize("claim", [
    "Therefore, only the training day's free recall score is considered for the next task.",
    "To qualify for the next task, a learner must have at least 6 correct terms on the free recall test from the training day.",
    "The recognition test is separate, and only training day scores are considered.",
    "A learner qualifies for the next task if and only if their free recall score is at least 6 out of 20, "
    "using only the free recall test from the training day, without adding recognition test points.",
    "To qualify for the next task, a learner must have a free recall score of at least 6 out of 18 terms from the training day, "
    "and recognition scores cannot be combined with free recall scores.",
    "Only scores from the training day count toward qualification.",
])
def test_policy_requires_more_than_a_log(claim):
    assert record_issue(claim, SCORES) == "record_as_rule"
    assert not record_issue(claim, SCORES + "\nFor this exercise, use only training day scores.")
    assert not record_issue(claim, SCORES + "\nOnly scores from the training day count.")
    assert not record_issue(claim, SCORES + "\nOnly training-day scores may be used to qualify.")
    assert not record_issue(claim, "A report lists scores from the training day.")


@pytest.mark.parametrize("claim", [
    "Only the training day scores are available for qualification decisions.",
    "Only the training day scores are considered in this summary.",
    "The log only includes scores from the training day.",
    "The learner scored 6 on the training day, so the learner qualifies.",
    "Does this mean only training day scores count?",
    "It is incorrect to say that only training day scores count.",
    "If only training day scores count, do not add any others.",
    "The log does not mean only training day scores count.",
    "Only scores from the following day count.",
])
def test_record_scope_preserves_descriptions_questions_and_examples(claim):
    assert not record_issue(claim, SCORES)


@pytest.mark.parametrize("claim", [
    "This is misleading because nonattendees were not tested (p4), so we cannot assume they failed or passed.",
    "We cannot compute a pass rate for all respondents because the test was only taken by attendees.",
    "Non-attendees did not take the test.",
    "Only the attendees were tested.",
])
def test_no_record_is_not_a_missing_test(claim):
    assert record_issue(claim, ABSENT) == "missing_as_untested"
    assert not record_issue(claim, ABSENT + "\nSuppose only attendees took the test. What follows?")
    assert not record_issue(claim, "Some attendees took the test.")


@pytest.mark.parametrize("claim", [
    "There are no scores for nonattendees.",
    "Only the attendees have recorded test scores.",
    "Nonattendees were not tested in the same room.",
    "We cannot say that nonattendees were not tested.",
    "It is unclear whether only attendees took the test.",
    "The claim that nonattendees were not tested is unsupported.",
    "Suppose the test was only taken by attendees.",
    "What if only attendees were tested?",
])
def test_unobserved_outcome_can_be_discussed(claim):
    assert not record_issue(claim, ABSENT)


def test_new_period_and_localized_claims():
    source = "The report lists only grades for the induction week."
    assert record_issue("Only induction week scores count.", source) == "record_as_rule"
    source = "日志仅记录培训当天的成绩。"
    assert record_issue("只有培训当天的成绩才有效。", source) == "record_as_rule"
    assert not record_issue("这不代表只有培训当天的成绩才有效。", source)
    source = "未记录未参训者的测验成绩。"
    assert record_issue("未参训者没有参加测验。", source) == "missing_as_untested"
    assert not record_issue("无法判断未参训者是否参加了测验。", source)


def test_asking_about_a_rule_does_not_supply_it():
    assert record_issue("Only induction week scores count.",
                        "The log contains scores from the induction week only. "
                        "Does this mean only induction week scores count?") == "record_as_rule"
    assert record_issue("Nonattendees were not tested.",
                        ABSENT + " Can we conclude that nonattendees were not tested?") == "missing_as_untested"
    assert not record_issue("Nonattendees were not tested.",
                            ABSENT + " If only attendees were tested, what follows?")
