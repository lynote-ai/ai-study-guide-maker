"""No transport. Exercise the same call path as the server."""
from types import SimpleNamespace
import asyncio
import json
import pytest
from app import llm,timing,prompts

CFG=SimpleNamespace(api_key="test",base_url="https://example.invalid",model="mock")

def run(monkeypatch,sequence):
    sent=[]
    class Client:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self,*err): pass
        async def post(self,url,headers,json):
            sent.append(json)
            why,result=sequence.pop(0)
            return llm.httpx.Response(200,json={"choices":[dict(finish_reason=why,message=dict(content=result))]})
    monkeypatch.setattr(llm.httpx,"AsyncClient",Client)
    trace=timing.GenerationTiming()
    token=timing.active.set(trace)
    try:
        result=asyncio.run(llm.chat_json(CFG,prompts.LESSON_SYSTEM,"private source",max_tokens=550))
    except llm.LLMError as exc:
        result=exc
    finally:
        timing.active.reset(token)
    t=trace.snapshot()
    assert len(sent)==t["requests"] and len(sent)<=2
    assert all(s["max_tokens"]==550 for s in sent)
    assert "private" not in json.dumps(t) and t["unknown"]==0
    return result,sent,t

@pytest.mark.parametrize("why",["length","max_tokens"])
def test_length_stop_never_accepts_parseable_fragment(monkeypatch,why):
    answer,calls,t=run(monkeypatch,[(why,'{"private draft":true}'),("stop",'{"done":true}')])
    assert answer=={"done":True} and t["truncated"]==t["operations"]["write"]["truncated"]==1
    retry=calls[1]["messages"][-1]["content"]
    assert "private draft" not in retry and "cut short" in retry

@pytest.mark.parametrize("first",[("length",'{}'),("stop",'bad')])
def test_second_cutoff_fails_closed_without_third_request(monkeypatch,first):
    result,calls,t=run(monkeypatch,[first,("length",'{"wrong":true}')])
    assert isinstance(result,llm.IncompleteOutput)
    assert t["truncated"]==1+int(first[0]=="length")

@pytest.mark.parametrize("parts",[[{"text":1}],["wrong"],[{"text":"{}"},{"other":"cut"}]])
def test_malformed_text_parts_are_not_silently_dropped(monkeypatch,parts):
    result,calls,t=run(monkeypatch,[("stop",parts)])
    assert isinstance(result,llm.LLMError) and len(calls)==1

def test_multipart_text(monkeypatch):
    result,calls,t=run(monkeypatch,[("stop",[{"text":"{"},{"text":'"ok":true}'}])])
    assert result=={"ok":True} and t["truncated"]==0
