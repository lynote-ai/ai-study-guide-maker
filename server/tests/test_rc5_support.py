"""The review must agree with the solution, the hint and the actual cited source."""
from copy import deepcopy
import pytest

from app import premises, writing


def ref(text, where="section 2"):
    return dict(quote=text, source_name="report", locator=where)


@pytest.mark.parametrize("known,fact,reason", [
    ("同年六月执行。", "会议在1907年召开。", "六月才执行。"),
    ("Revised in the same year.", "The record was dated 1917.", "The rule changed after the record."),
    ("两组成绩都有记录。", "同一场次使用同一张试卷，两个组没有重叠。", "由人数和班均分求加权平均数。"),
    ("Only means were reported.", "The disjoint groups took the same exam.", "Compute the combined mean."),
    ("单位为秒。", "同一天的两次观察为一组。", "按同日分组，再计算差值。"),
    ("只列时间表。", "没有保存测验结果。", "测验成绩未被保存。"),
    ("总人数不变。", "复查后从甲组调整为乙组。", "复核只是改变分类。"),
])
def test_preserve_precise_local_context(known, fact, reason):
    q=dict(stem="Why?", explanation=reason, evidence=[ref(known)])
    points=[ref(known),ref(fact)]
    snapshot=deepcopy((q,points))
    fixed=premises.cite_missing_premise(q,points)
    assert fixed["evidence"]==points
    assert snapshot==(q,points)
    assert premises.cite_missing_premise(fixed,points)==fixed
    assert premises.cite_missing_premise(q,[ref(known),ref(fact,"other page")])==q
    assert premises.cite_missing_premise(q,points+[ref(fact)])==q


@pytest.mark.parametrize("cited,other,solution", [
    ("同年开始。","会议纪要有1234页。","确认年份。"),
    ("同年开始。","会议纪要提到1980年和1998年。","确认年份。"),
    ("同年开始。","如果在1999年批准，第二天生效。","确认年份。"),
    ("两组的测验。","两班使用不同试卷且没有交叉。","合并平均分。"),
    ("Recorded the averages.", "Both classes took the same test.", "A weighted average."),
    ("列出两组。","两次观察都在同一天。","按同日分组。"),
    ("只报告均值。","未保存编号。","测验成绩未被保存。"),
])
def test_no_guessing(cited,other,solution):
    q=dict(stem="Why?",explanation=solution,evidence=[ref(cited)])
    assert premises.cite_missing_premise(q,[ref(cited),ref(other)])==q


def sample():
    return dict(stem="Which total?",hint="Check the sum.",correct_id="left",
                options=[dict(id="left",text="35"),dict(id="right",text="40")],
                explanation="The total is 35.",evidence=[ref("There are 35.")],kind="recall")


@pytest.mark.parametrize("fields",[
    dict(proof_choice="right",hint_ok=True),dict(proof_choice="left",hint_ok=False),
    dict(proof_choice="left"),dict(hint_ok=True),dict(proof_choice=["left"],hint_ok=True),
    dict(proof_choice="left",hint_ok=1),dict(proof_choice="",hint_ok=True),
])
def test_conflicting_proof_overrides_positive_vote(fields):
    rating=dict(supported=True,application=False,**fields)
    assert writing._approved_question(sample(),rating,1,{}) is None


def test_evidence_positions_are_local_to_review_and_are_not_source_metadata():
    q=sample()
    citations=[*q["evidence"],ref("Each box holds five.")]
    draft=dict(lesson_md="A total.",summary_md="Sum.",citations=citations,questions=[q])
    obj=writing._chapter_for_review(1,dict(title="Unit",overview="Use facts"),draft)
    assert [x["position"] for x in obj["evidence"]]==[1,2]
    assert all("position" not in p for p in citations)
    rating=dict(supported=True,application=False,proof_choice="left",hint_ok=True,
                add_evidence=[dict(chapter=1,position=2)])
    fixed=writing._approved_question(q,rating,1,{1:citations})
    assert fixed["evidence"]==citations and len(q["evidence"])==1
