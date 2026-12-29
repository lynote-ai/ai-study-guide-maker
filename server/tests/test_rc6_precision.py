from copy import deepcopy
import pytest

from app.precision import clarify_mean_precision


def problem(proof, key="12.33", other="13", stem="What is the mean score?"):
    return dict(stem=stem, explanation=proof, correct_id="a",
                options=[dict(id="a", text=key),dict(id="b", text=other)],
                evidence=[dict(quote="Scores are measured in points.")])


@pytest.mark.parametrize("key,proof,stem,expected",[
    ("12.33","37 / 3 ≈ 12.33.","What is the average?","2 decimal places"),
    ("12","37 ÷ 3 = 12.333..., rounded to 12.","Compute the mean.","nearest integer"),
    ("12.3分","37 ÷ 3 约为 12.3 分。","平均分是多少？","小数点后1位"),
])
def test_only_stem_changes(key, proof, stem, expected):
    q=problem(proof,key,"14分" if key.endswith("分") else "14",stem)
    orig=deepcopy(q)
    revised=clarify_mean_precision(q)
    assert expected in revised["stem"]
    assert revised == dict(q,stem=revised["stem"]) and q==orig
    assert clarify_mean_precision(revised)==revised


@pytest.mark.parametrize("q",[
    problem("Use 37/3 = 12.33."),
    problem("37/3 ≈ 12.33",other="12.332"),
    problem("25/2 ≈ 12",key="12"),
    problem("37 ÷ 3 gives the final value."),
    dict(problem("37/3 ≈ 12.33"),evidence=[dict(quote="Give exact marks.")]),
])
def test_no_unjustified_or_ambiguous_approximation(q):
    assert clarify_mean_precision(q) is None


@pytest.mark.parametrize("q",[
    problem("36/3 = 12.",key="12"),
    problem("37/3 ≈ 12.33",stem="Give the mean to two decimal places."),
    problem("37/3 ≈ 12.33",stem="How much time is left?"),
    problem("37/3 ≈ 12.33",other="Unknown"),
    problem("37/3 + 2."),
    problem("The mean cannot be computed."),
])
def test_leave_unrelated_or_exact_results_to_normal_review(q):
    assert clarify_mean_precision(q)==q


def test_verified_mean_fixes_symbol_and_explicit_precision_together():
    q=problem("共37分，37 ÷ 3 = 12.33分（精确分数为37/3）。","12.33分","13分","平均分？")
    fixed=clarify_mean_precision(q)
    assert "小数点后2位" in fixed["stem"] and "≈ 12.33分" in fixed["explanation"]
    assert fixed["options"]==q["options"] and "=" in q["explanation"]


def test_rejected_option_is_not_an_unsupported_price_claim():
    from app.reasoning_scope import unsupported_tariff
    quote="The tariff gives no rounding rule for partial periods."
    claim="Option a assumes the partial period is free"
    assert not unsupported_tariff(claim+", which is not stated.",quote)
    assert unsupported_tariff(claim+", which is true.",quote)
    assert unsupported_tariff("The cost is unknown. The partial period is free.",quote)
