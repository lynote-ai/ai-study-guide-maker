"""Veto two affirmative claims that go beyond an explicit record limitation."""
from __future__ import annotations

import re


_MISSING = re.compile(
    r"\bno (?:(?:test|quiz|exam) )?(?:results|scores) for (?:the )?non[- ]?(?:attendees|participants)\b"
    r"|\b(?:results|scores) for (?:the )?non[- ]?(?:attendees|participants) (?:are|were) (?:missing|not recorded)\b"
    r"|(?:未|没有)记录未(?:参训|参加|出席)者的(?:测验|测试|考试)?(?:成绩|结果)"
)
_UNTESTED = re.compile(
    r"\bnon[- ]?(?:attendees|participants) (?:were not tested|weren't tested|did not take (?:the )?"
    r"(?:practical )?(?:test|quiz|exam))\b(?! (?:in|on|at|by|until|for|under)\b)"
    r"|\b(?:did not|didn't) test (?:any |the )?non[- ]?(?:attendees|participants)\b"
    r"|\b(?:test|quiz|exam) was (?:only (?:taken by|given to)|(?:taken by|given to) only) (?:the )?attendees\b"
    r"|\bonly (?:the )?attendees (?:were tested|took (?:the )?(?:practical )?(?:test|quiz|exam))\b"
    r"|未(?:参训|参加|出席)者(?:均|都)?(?:未|没有)(?:参加|接受)(?:测试|测验|考试)"
    r"|只有参训者参加了?(?:测试|测验|考试)"
)
_WINDOW = re.compile(
    r"\b(?:log|record|report)s? (?:only )?(?:contains?|lists?|shows?|includes?|covers?) "
    r"(?:only )?(?:scores|results|grades) (?:only )?(?:from|for|on) (?:the )?"
    r"(?P<period>[a-z]{2,18} (?:day|week|month))(?: only)?\b"
    r"|(?:日志|记录表|档案)(?:只|仅)(?:记录|收录|包含|保存)了?(?P<when>[\u4e00-\u9fff]{2,6}(?:当天|当日|日|周))的?(?:成绩|分数)"
)
# @ stands for the specific period in the source log. Availability for
# inspection is weaker than an explicit condition on qualifying.
_SCORE = (r"(?:@(?:'s)? (?:[a-z]+ ){0,3}(?:scores?|results?|tests?)"
          r"|(?:[a-z]+ ){0,3}(?:scores?|results?|tests?) (?:from|on) (?:the )?@)")
# The source may supply a period-specific policy separately from the log.
# Keep "available in the log" distinct from "accepted for qualification".
_EXCLUDED = (
    r"(?:no other day's scores? (?:are|is)|scores? from (?:any )?other days? (?:are|is) not)"
    r" (?:accepted|considered|counted|valid)"
)
_RULE = re.compile(
    rf"\bonly (?:the )?{_SCORE}(?: log|, as recorded in (?:the )?(?:[a-z]+ )?log,)? "
    r"(?:counts?\b|(?:is|are|can be) (?:considered|accepted|valid)"
    r"(?=$|[.,;?!\n]| for (?:the next task|qualification|eligibility|advancement)))"
    rf"|\b{_EXCLUDED}(?=$|[.,;?!\n]| for (?:the next task|qualification|eligibility|advancement))"
    r"|\b(?:log|record|report) (?:contains|includes|shows|lists) (?:only )?scores (?:only )?from (?:the )?@"
    r"(?: only)?,? (?:so|therefore) (?:this|the|that) score (?:is valid|counts)\b"
    r"|\b(?:to qualify|to advance|for (?:qualification|eligibility)|qualif(?:ies|y) for)\b"
    r"[^.;?!。；！？@\n]{0,48}\b(?:must|needs?|requires?|if and only if)\b[^.;?!。；！？@\n]{0,85}"
    r"\b(?:terms?|scores?|results?|tests?|out of \d+) (?:from|on) (?:the )?@"
    r"|\b(?:eligibility|qualification(?: decisions?)?|advancement) "
    rf"(?:depends solely on|requires|(?:is|must be) based (?:solely|only) on) (?:the )?{_SCORE}"
    r"|(?:只有|仅限|只计入)@的?(?:成绩|分数)(?:才)?(?:有效|计入|算数|算作)"
    r"|(?:晋级|资格|达标)(?:条件)?(?:要求|只看|仅看|只计入)@的?(?:成绩|分数)"
)
_GUARDED = re.compile(
    r"\b(?:if(?! and only if)|unless|suppose|assum(?:e|ing)|whether|unknown|unclear|"
    r"cannot|can't|do not assume|do(?:es)? not (?:say|mean|show|imply|prove|state|require)|no evidence|not known|no proof|"
    r"not necessarily|incorrect|wrong|false|unsupported|mistake|not true|not established|no rule|no basis|"
    r"not the case|not a rule|no reason|not stated|not supported|not justified|unjustified|doesn't (?:mean|imply|prove))\b"
    r"|假设|如果|假如|是否|不能|无法|不可|并非|不代表|不意味|未必|不一定|误以为|错误|不成立"
)


def _asserts(pattern: re.Pattern[str], text: str, *, premise: bool = False) -> bool:
    for sentence in re.findall(r"[^.!?。！？\n]+[?？]?", text):
        # A stem may posit a new condition. Asking if it follows does not posit it.
        if premise and re.search(r"\b(?:if|assume|suppose|assuming|given that)\b|假设|如果|已知", sentence):
            if pattern.search(sentence):
                return True
        if sentence.endswith(("?", "？")):
            continue
        for hit in pattern.finditer(sentence):
            left = re.split(r"[;；]|\b(?:because|therefore|however)\b|因为|因此|然而", sentence[:hit.start()])[-1]
            right = re.split(r"[;；]|,\s*(?:so|therefore|and|because|we (?:do|can))\b|，(?:所以|因此|且)", sentence[hit.end():])[0]
            if re.search(r"\b(?:must not|need not|not required|not necessarily)\b", hit[0]):
                continue
            if not _GUARDED.search(left) and not _GUARDED.search(right):
                return True
    return False


def record_issue(text: str, source: str) -> str:
    """Source may include scenario facts and instructions supplied in the stem."""
    source = source.lower().replace("’", "'")
    text = text.lower().replace("’", "'")
    if _MISSING.search(source) and _asserts(_UNTESTED, text) and not _asserts(_UNTESTED, source, premise=True):
        return "missing_as_untested"
    for match in _WINDOW.finditer(source):
        if match["period"] and "only" not in match[0].split():
            continue
        when = match["period"] or match["when"]
        anchor = re.compile(r"\b" + when.replace(" ", "[- ]") + r"\b" if match["period"] else when)
        claim = anchor.sub("@", text.replace("@", " "))
        evidence = anchor.sub("@", source.replace("@", " "))
        if not _asserts(_RULE, claim) or _asserts(_RULE, evidence, premise=True):
            continue
        if not re.search(
            rf"\b(?:use|count|accept|consider) only (?:the )?{_SCORE}"
            rf"|\bonly (?:the )?{_SCORE} (?:may|must|can) be used\b"
            r"|(?:只|仅)(?:采用|计算|使用)@的?(?:成绩|分数)",
            evidence,
        ):
            return "record_as_rule"
    return ""


def focus_score_proof(q: dict) -> dict:
    """Drop a detached log-based justification only for a directly verified score.

    Require a cited threshold, a single named score within range, an affirmative
    key and a separate conclusion. Log coverage cannot establish admissibility.
    Every surviving premise must still pass the reviewer and the solver.
    """
    text = q["explanation"]
    if "so this score is valid" not in text.lower():
        return q
    stem = q["stem"].lower()
    answer = next(o["text"] for o in q["options"] if o["id"] == q["correct_id"])
    scores = _TEST_SCORE.findall(stem)
    if (len(scores) != 1 or scores[0][1] != "free recall" or not re.match(r"yes\b", answer, re.I)
            or re.search(r"\b(?:log|only|except|unless|incorrect|before|after|not)\b", stem + " " + answer.lower())):
        return q
    score = int(scores[0][0]) if len(scores[0][0]) < 6 else -1
    quotes = [p["quote"].strip().lower() for p in q["evidence"]]
    rules = [m.groups() for src in quotes if (m := re.fullmatch(
        r"the next task requires at least (\d{1,4}) terms on the free recall test out of (\d{1,4}) possible terms\.", src))]
    if len(rules) != 1 or not int(rules[0][0]) <= score <= int(rules[0][1]):
        return q
    parts = text.split(". ")
    if len(parts) < 3 or not parts[-1].lower().endswith("the learner qualifies."):
        return q
    clause, sep, suffix = parts[-2].lower().partition(", so this score is valid")
    if (not sep or suffix or clause + "." not in quotes or not _WINDOW.search(clause)
            or (score == int(rules[0][0]) and "above" in parts[-3].lower())
            or not re.search(rf"\b{score}\b.{{0,24}}\b(?:at least|above)\s+{rules[0][0]}\b", parts[-3], re.I)):
        return q
    return {**q, "explanation": ". ".join(parts[:-2] + [parts[-1]]),
            "hint": "Which score does the rule use, and how does it compare with the threshold?"}


# An untyped score in a log cannot override a different, explicitly named
# assessment. Require both numbers and the *same* assessment in the proof.
_LOG_SCORE = re.compile(
    r"\blog (?:also )?(?:shows|lists|includes|contains) (?:a )?"
    r"(?P<test>(?:free recall|recognition) )?score (?:of )?(?P<value>\d+)\b"
)
_TEST_SCORE = re.compile(
    r"\b(?:recalls?|recalled|scored|scores) (\d+)(?: terms?)? on (?:the )?(free recall|recognition) test\b"
)
_OFFSET = re.compile(
    r"^ from (?:[a-z]+ ){0,5}(?:the day before|the (?:previous|next|following) day|a different day|another day)\b"
)


def record_question_issue(stem: str, answer: str, explanation: str, source: str) -> str:
    """Keep the scenario separate from the source when checking inconsistent logs."""
    source = source.lower()
    if not any((m["period"] or "").endswith(" day") and "only" in m[0].split() for m in _WINDOW.finditer(source)):
        return ""
    if issue := record_issue(answer, source + "\n" + stem):
        return issue
    stem = stem.lower()
    proof = explanation.lower()
    if re.search(r"\b(?:mistake|mistaken|erroneous|incorrect|conflict|contradict\w*|corrected|"
                 r"overrides?|supersedes?|official|separate log|new log|another log)\b", stem + "\n" + source):
        return ""
    if _GUARDED.search(stem) or re.search(r"\b(?:imagine|hypothetical)\b", stem):
        # A hypothetical can change what the log says. Its explanation
        # cannot simply deny the explicitly given entry.
        if not re.search(r"\b(?:score|result) is not (?:recorded )?in (?:the )?log\b", proof):
            return ""
    for logged in _LOG_SCORE.finditer(stem):
        if _OFFSET.match(stem[logged.end():]):
            return "log_conflict"
        if logged["test"] or not _asserts(_LOG_SCORE, proof):
            continue
        for value, test in _TEST_SCORE.findall(stem):
            if value == logged["value"]:
                continue
            if any(m["test"] == test + " " and m["value"] == logged["value"] for m in _LOG_SCORE.finditer(proof)):
                return "log_conflict"
    return ""
