"""Offline regression tests for credential handling in the benchmark client."""

import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import run as bench  # noqa: E402

MARKER = "offline-credential-sentinel"
URL = "https://model.invalid/v1"


def error(code, message):
    body = json.dumps({"error": {"message": message}}).encode()
    return urllib.error.HTTPError(URL, code, "failure", {}, io.BytesIO(body))


def batch():
    return bench.batch_client(URL, MARKER, 20, bench.new_usage(), bench.Spend(0), 1, 1, lambda line: None)


def test_no_provider_error_message_in_results():
    client = bench.http_client(URL, MARKER, 20, bench.new_usage(), bench.Spend(0))
    with patch.object(bench, "request", side_effect=error(401, MARKER)):
        with pytest.raises(bench.BenchError, match="^HTTP 401$"):
            client("test", [], {})
    assert bench.http_error(error(403, "not available " + MARKER)) == "HTTP 403"


def test_limit_retry_works_without_persisting_error_text():
    done = {"id": "test", "status": "completed", "results": []}
    with patch.object(bench, "request", side_effect=[error(403, "Key LIMIT " + MARKER), done]):
        with patch.object(bench.time, "sleep") as sleep:
            assert batch()("test", []) == {}
            sleep.assert_called_once_with(120)


def test_batch_reports_fixed_errors():
    row = {"custom_id": "q", "error": {"message": MARKER}}
    response = {"id": "test", "status": "completed", "results": [row]}
    with patch.object(bench, "request", return_value=response):
        assert str(batch()("test", [])["q"]) == "batch row error"
    with patch.object(bench, "request", return_value={"id": "test", "status": "failed", **row}):
        with pytest.raises(bench.BenchError, match="^batch failed$"):
            batch()("test", [])


def test_authenticated_request_disallows_redirects():
    with patch.object(urllib.request, "build_opener") as build:
        build.return_value.open.return_value = io.BytesIO(b'{"ok":true}')
        assert bench.request("POST", URL, MARKER, {}) == {"ok": True}
        req = build.return_value.open.call_args.args[0]
        assert req.get_header("Authorization") == "Bearer " + MARKER
        assert "Authorization" not in req.headers
        handler = build.call_args.args[0]
        assert handler.redirect_request(req, None, 302, "", {}, URL + "/moved") is None


def test_echoed_key_never_reaches_replies_or_metadata():
    payload = json.dumps({"id": "test", "content": "Bearer " + MARKER}).encode()
    with patch.object(urllib.request, "build_opener") as build:
        build.return_value.open.side_effect = lambda *a, **k: io.BytesIO(payload)
        with pytest.raises(bench.BenchError) as problem:
            bench.request("GET", URL, MARKER)
        assert MARKER not in str(problem.value)
        assert MARKER not in bench.key_status(URL, MARKER)


@pytest.mark.parametrize("url", ["http://provider.invalid", "https://name@provider.invalid"])
def test_remote_key_transport_rejected_before_open(url):
    with patch.object(urllib.request, "build_opener") as build:
        with pytest.raises(bench.BenchError):
            bench.request("GET", url, MARKER)
        build.assert_not_called()


def test_local_http_endpoint_remains_usable():
    with patch.object(urllib.request, "build_opener") as build:
        build.return_value.open.return_value = io.BytesIO(b'{"ok":true}')
        assert bench.request("GET", "http://127.0.0.1:8080/v1", MARKER) == {"ok": True}
