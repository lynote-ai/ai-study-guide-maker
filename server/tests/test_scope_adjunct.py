from copy import deepcopy

import pytest

from app.feedback import method_hint, inconsistent_conclusion
from app.scenario_scope import explicit_population


def item(stem, explanation="Trace the operation.", choices=("75%", "80%", "55%")):
    return {"stem":stem,"correct_id":"c","explanation":explanation,"hint":"Calculate.",
            "options":[{"id":i,"text":s} for i,s in zip("cab",choices)],
            "kind":"application","evidence":[{"quote":"原批次全部完成检验。"}]}


BASE = "某批到货40件，初报不合格12件，复核后2件改为合格。更正后合格率是多少？"


@pytest.mark.parametrize("stem", [BASE,BASE.replace("初报不合格12件","初检有12件不合格"),
    BASE.replace("复核后2件改为合格","复核后确认其中2件误判（均由不合格改为合格）")])
def test_add_scoped_assumption_to_new_example_only(stem):
    q=item(stem)
    original=deepcopy(q)
    new=explicit_population(q)
    assert new["stem"].startswith("本题假设") and new["stem"].endswith(stem)
    assert dict(new,stem=stem)==original and q==original
    assert explicit_population(new)==new


@pytest.mark.parametrize("stem", [
    BASE.replace("某批","原记录"), BASE.replace("某批","该批"),
    BASE.replace("初报","部分抽检，初报"), BASE.replace("初报","未全部检验，初报"),
    BASE.replace("2件改","25件改"), BASE.replace("40件","11件"),
    BASE.replace("40件","50件"), BASE.replace("合格率是","不合格率是"),
    BASE.replace("更正后","新到货5件，更正后"), BASE.replace("更正后","是否有足够信息判断"),
    BASE.replace("改为合格","改为不合格"), BASE.replace("某批","某批仅检查其中的样本，"),
])
def test_never_fill_missing_quantity_or_overrule_existing_condition(stem):
    q=item(stem)
    assert explicit_population(q)==q


def test_ambiguous_rounding_or_unknown_is_not_graded():
    for choices in [("75%", "75.0%", "50%"), ("75%", "80%", "无法确定")]:
        q=item(BASE,choices=choices)
        assert explicit_population(q)==q
    q=item(BASE)
    assert explicit_population(dict(q,kind="recall"))["stem"]==BASE
    assert explicit_population(dict(q,evidence=[]))["stem"]==BASE


def test_explicit_rounding_in_revised_exercise():
    stem=BASE.replace("40件","36件")
    q=item(stem,choices=("72.2%", "80%", "60%"))
    assert "保留1位小数" in explicit_population(q)["stem"]


@pytest.mark.parametrize("sentence,disagree", [
    ("因此最终输出是B。",True), ("所以最后数值为A。",False),
    ("Thus the result is B.",True), ("Therefore, the output is A.",False),
    ("If the rule changed, the result is B.", False), ("答案是选项B。",False),
    ("因此如果中格改变，结果是B。",False),("The intermediate state is B.",False),
])
def test_compare_displayed_symbol_not_choice_id(sentence,disagree):
    q=item("What is the output?",sentence,("A","B","C"))
    assert inconsistent_conclusion(q) is disagree


@pytest.mark.parametrize("answer,hint", [("记录E","因此最早留下的是E。"),("5","总数减去容量再加一，9-5+1=5。"),
    ("记录3","输入完成后，最早留下的是记录3。")])
def test_replace_hint_that_discloses_cache_result(answer,hint):
    q=item("缓存中最早保留的记录是哪一条？",choices=(answer,"8","9"))
    q["hint"]=hint
    assert answer not in method_hint(q) and hint!=method_hint(q)
