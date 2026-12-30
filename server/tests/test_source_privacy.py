"""No real key, network request or user-supplied URL is required."""
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from app import llm, parse
from app.config import Settings


def test_configuration_repr_omits_both_credentials_and_endpoint():
    cfg = Settings("marker", "https://endpoint.invalid", "chat", "audio", Path("."), 8080)
    assert "marker" not in repr(cfg)
    assert "endpoint.invalid" not in repr(cfg)
    assert cfg.llm_configured


@pytest.mark.parametrize("url", [
    "https://marker@domain.invalid/a",
    "https://domain.invalid/a?%61pi_key=marker",
    "https://domain.invalid/a?access-token=marker",
    "https://domain.invalid/a?X-Amz-Signature=marker",
    "https://youtu.be/abcdefghijk?token=marker",
])
def test_sensitive_links_rejected_before_resolution(monkeypatch, url):
    spy = Mock(side_effect=AssertionError)
    monkeypatch.setattr(parse, "_reject_host", spy)
    monkeypatch.setattr(parse, "_youtube_text", spy)
    with pytest.raises(parse.ParseError) as err:
        parse.parse_url(url)
    assert "marker" not in str(err.value)
    spy.assert_not_called()


def test_source_title_fallback_only_keeps_hostname(monkeypatch):
    monkeypatch.setattr(parse, "_reject_host", lambda host: None)
    fetch = Mock(return_value=("", "<p>This is a public class note about memory.</p>"))
    monkeypatch.setattr(parse, "_fetch_html", fetch)
    title, spans = parse.parse_url("https://domain.invalid/marked?lang=en#private")
    assert title == "domain.invalid"
    assert spans
    fetch.assert_called_once_with("https://domain.invalid/marked?lang=en")


def test_fetch_failure_hides_raw_url(monkeypatch):
    monkeypatch.setattr(parse, "_reject_host", lambda host: None)
    monkeypatch.setattr(parse, "_fetch_html", Mock(side_effect=httpx.ConnectError("marker")))
    with pytest.raises(parse.ParseError) as err:
        parse.parse_url("https://domain.invalid/marker")
    assert "marker" not in str(err.value)


def test_redirect_target_checked_before_resolution(monkeypatch):
    spy = Mock(side_effect=AssertionError)
    monkeypatch.setattr(parse, "_reject_host", spy)
    with pytest.raises(parse.ParseError):
        parse._reject_private_url("https://domain.invalid/doc?sig=marker")
    spy.assert_not_called()


@pytest.mark.parametrize("base", [
    "http://model.invalid/v1", "https://account@model.invalid", "https://model.invalid?token=marker",
])
def test_no_bearer_to_cleartext_or_credential_urls(base):
    cfg = Settings("marker", base, "chat", "audio", Path("."), 8080)
    with pytest.raises(llm.ConfigurationError) as err:
        llm._model_url(cfg, "chat/completions")
    assert "marker" not in str(err.value)


@pytest.mark.parametrize("base", [
    "http://localhost:8080/v1", "http://[::1]/v1", "https://model.invalid/v1",
])
def test_supported_model_endpoints(base):
    cfg = Settings("marker", base, "chat", "audio", Path("."), 8080)
    assert llm._model_url(cfg, "audio/transcriptions") == base + "/audio/transcriptions"


def test_do_not_show_model_output_that_echoes_key():
    cfg = Settings("offline-marker", "https://model.invalid", "chat", "audio", Path("."), 8080)
    with pytest.raises(llm.LLMError) as err:
        llm._checked_text("returned " + cfg.api_key, cfg)
    assert cfg.api_key not in str(err.value)
    assert llm._checked_text("lesson", cfg) == "lesson"
