"""Offline contrasts with unseen values. No provider or campaign files required."""
import asyncio
import json

import pytest

from app import feedback, practice, revision, teaching, validation, writing
from app.reasoning_scope import claim_issue, narrow_denial, question_issue


def facts(*lines):
    return [dict(pid=f"p{i}", quote=text, source_name="manual", locator="paragraph")
            for i, text in enumerate(lines, 1)]


def item(stem, key="Yes", explanation="Use the rule.", hint="Check the premise."):
    return dict(stem=stem, options=[dict(id="a", text=key),dict(id="b",text="Unknown")],
                correct_id="a", hint=hint, explanation=explanation, kind="application",
                evidence=[writing._cite(facts("Use the rule.")[0])])


@pytest.mark.parametrize("n", ["1863", "1992", "2005"])
def test_year_before_comma_is_not_a_thousands_separator(n):
    assert ("year",n) in practice._anchors(f"The site opened in {n}, then moved again.")
    assert ("year",n) not in practice._anchors(f"The site opened with {n},000 units.")


@pytest.mark.parametrize("text,expected",[
    ("所有记录大小相同。", True), ("这意味着所有记录在缓存中占用的空间相同。", True),
    ("所以不能推断所有记录大小相同。", False), ("所有记录大小相同吗？", False),
    ("只看写入顺序，无法确认各记录大小相同。", False),
    ("All records have the same size.", True), ("We cannot prove all records have the same size.", False),
])
def test_observed_count_does_not_imply_equal_sizes(text,expected):
    source = "日志只报告写入顺序，不含记录大小。No record sizes were given."
    assert bool(claim_issue(text,source)) == expected
    assert teaching.unsupported_claim(text, facts(source)) == expected


@pytest.mark.parametrize("ask,answer,flag",[
    ("Can we enter at noon?", "Yes, it closes at six.", True),
    ("Will it be open at noon?", "Yes, closing is later.", True),
    ("If the gallery opens at noon, can we enter at one?", "Yes, closing is later.", False),
    ("Can we enter at noon?", "It is uncertain because opening times are missing.", False),
    ("When does it close?", "Six.", False),
    ("中午能否入内？", "可以，因为下午才关门。", True),
])
def test_missing_opening(ask,answer,flag):
    pts=facts("Closing is at six. No opening times are given.", "六点闭馆，未给出开门时间。")
    assert (question_issue(item(ask,answer),pts)=="opening_unknown") == flag


@pytest.mark.parametrize("ask,key,flag",[
    ("Among attendees, 8 passed. What percentage of all respondents who passed is recorded?", "10%",True),
    ("Among attendees, 8 passed. What fraction of all respondents who passed can be inferred?", "Unknown",False),
    ("Among attendees, 8 passed and no others passed. What share of all respondents who passed is reported?", "10%",False),
    ("Among attendees, 8 passed. What share of attendees passed?", "20%",False),
    ("Among attendees, 8 passed. What share of all respondents attended and passed?", "10%",False),
    ("在参训者中有八人完成。全体受访者的完成率为多少？", "10%",True),
])
def test_unobserved_complement(ask,key,flag):
    pts=facts("There are no results for non-attendees.", "未记录未参加者的成绩。")
    assert (question_issue(item(ask,key),pts)=="unknown_complement") == flag


def test_unjustified_order_only_when_no_procedure_is_stated():
    pts=facts("Compute stock after dispatched and reserved units.")
    q=item("What is the first step in calculating stock?", "Subtract reserved units")
    q["options"][1]["text"]="Subtract dispatched units"
    assert question_issue(q,pts)=="unordered_steps"
    assert not question_issue(q,pts+facts("First subtract dispatched units."))
    assert not question_issue(dict(q,stem="Which operation counts stock committed to customers?"),pts)


def test_missing_fee_rule_never_authorizes_admission():
    pts=facts("通知未说明收费方式。")
    q=item("这组申请者符合条件吗？","能", "人数足够，因此可以申请。收费方式不影响申请资格。")
    assert narrow_denial(q,pts)==q
    assert practice.prepare_candidate(q,pts) is None
    deny=item(q["stem"],"不能，人数不够", "人数不足，不能申请。收费方式不影响申请资格。")
    assert narrow_denial(deny,pts)["explanation"]=="人数不足，不能申请。"
    assert narrow_denial(deny, facts("检查人数。"))==deny
    assert narrow_denial(dict(deny,stem="收费方式重要吗？"),pts)["explanation"]==deny["explanation"]


@pytest.mark.parametrize("stem,hint,remove",[
    ("甲班和丁班合并后的平均分是多少？","平均分应更接近乙班。","乙班"),
    ("访问下标的长度是多少？","结束下标减起始下标加1，末尾不包含。","加1"),
    ("The worker completes jobs in arrival order. How many jobs are left?",
     "Check before new jobs are started.","started"),
])
def test_misdirected_method_hint(stem,hint,remove):
    q=item(stem,hint=hint)
    assert remove not in feedback.method_hint(q)
    assert q["hint"]==hint


@pytest.mark.parametrize("formula,ok",[
    ("7 mugs × 8 credits per mug = 56 credits.", True),
    ("7 paid mugs × 8 credits per mug = 56 credits. Total 56.", True),
    ("7 mugs times 8 credits per mug, which equals 56 credits.", True),
    ("7 mugs × 8 credits per mug = 57 credits.", False),
    ("7 mugs × 8 credits per mug = 8 credits.", False),
    ("7 mugs × 8 credits per jug = 56 credits.", False),
    ("7 mugs × 8 credits per mug = 56 euros.", False),
    ("7 mugs × 7 credits per mug = 49 credits.", False),
    ("9 mugs × 8 credits per mug = 72 credits.", False),
    ("Total 56. 7 mugs × 8 credits per mug = 56 credits.", False),
])
def test_unit_calculation(formula,ok):
    pts=facts("Only 7 mugs were paid for.", "The price was 8 credits per mug.")
    lesson=teaching.assemble([dict(text=formula, point_ids=["p1","p2"])],pts)
    assert (not validation.validate_lesson(lesson,"Use paid units.",pts))==ok


def test_product_cannot_join_different_files():
    pts=facts("Only 7 mugs were paid for.", "The price was 8 credits per mug.")
    pts[1]["source_name"]="other"
    step=dict(text="7 mugs × 8 credits per mug = 56 credits.",point_ids=["p1","p2"])
    assert validation.validate_lesson(teaching.assemble([step],pts),"Apply the rate.",pts)


def test_step_repair_preserves_valid_work_and_rechecks_the_response(monkeypatch):
    pts=facts("Each shelf has eight slots. A rack contains several shelves.",
              "Each rack reserves two slots for inspection.")
    kept=dict(text="Count the shelves in a rack.",point_ids=["p1"])
    wrong="Each shelf supplies 8 - 2 = 6 slots."
    replacement="Subtract the inspection allowance once from the total rack capacity."
    draft=dict(steps=[kept,dict(text=wrong,point_ids=["p2"])],summary_md="Trace the capacity.")
    for proposal,approved in [(replacement,True),(wrong,False)]:
        async def send(cfg,system,user,**kwargs):
            req=json.loads(user)
            assert req["repair"]==[dict(index=2,point_ids=["p2"],reason="unit_scope")]
            assert req["kept"]==[dict(index=1,text=kept["text"])]
            return dict(updates=[dict(index=2,text=proposal)],summary_md="Reserve only once per rack.")
        result=asyncio.run(revision.repair_sections(None,{},pts,draft,send))
        assert result["partial_lesson"] is not approved
        assert kept["text"] in result["lesson_md"] and wrong not in result["lesson_md"]
        assert (replacement in result["lesson_md"])==approved
        assert bool(result["summary_md"])==approved


def test_contradiction_veto_after_solver_reintroduces_context():
    pts=facts("The gallery closes at six.", "No opening hours are given.")
    q=item("Can we enter at noon?", "Yes, the gallery closes at six.")
    q['evidence']=[writing._cite(pts[0])]
    response={"matches":["a"], "point_ids":["p1","p2"]}
    assert not teaching._verified_answer(q,response,{p["pid"]:writing._cite(p) for p in pts})
