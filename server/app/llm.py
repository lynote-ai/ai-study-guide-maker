"""OpenAI-compatible chat client. The key stays in the Authorization header."""

from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager, nullcontext
from contextvars import ContextVar
from time import perf_counter

import httpx

from . import timing
from .config import Settings


_session: ContextVar[tuple[asyncio.Task, Settings, httpx.AsyncClient] | None] = ContextVar(
    "guide_chat_session", default=None
)


@asynccontextmanager
async def generation_client(settings: Settings):
    """Reuse one connection pool for the sequential calls in a single guide."""
    async with httpx.AsyncClient(timeout=120.0) as client:
        token = _session.set((asyncio.current_task(), settings, client))
        try:
            yield
        finally:
            _session.reset(token)


def _chat_client(settings: Settings):
    session = _session.get()
    # A child task can inherit the parent's context but not its pool.
    if session and session[0] is asyncio.current_task() and session[1] is settings:
        client = session[2]
        # Each prompt was previously sent with a fresh cookie jar. Preserve that
        # boundary while keeping the TCP/TLS connection alive.
        if getattr(client, "cookies", None):
            client.cookies.clear()
        return nullcontext(client)
    return httpx.AsyncClient(timeout=120.0)


class LLMError(Exception):
    pass


class IncompleteOutput(LLMError):
    """A length stop is explicit, even when the JSON happens to parse."""


class ConfigurationError(LLMError):
    """Permanent provider configuration failures should stop the whole job."""


def _model_url(settings: Settings, path: str) -> str:
    """Never place a bearer token on a remote cleartext connection."""
    try:
        endpoint = httpx.URL(settings.base_url)
    except (httpx.InvalidURL, ValueError):
        raise ConfigurationError("Invalid model endpoint.") from None
    local = endpoint.host in {"localhost", "127.0.0.1", "::1"}
    if not endpoint.host or endpoint.userinfo or endpoint.query or endpoint.fragment:
        raise ConfigurationError("Use a model base URL without credentials, query or fragment.")
    if endpoint.scheme != "https" and not (endpoint.scheme == "http" and local):
        raise ConfigurationError("Use HTTPS for remote model endpoints.")
    return f"{settings.base_url.rstrip('/')}/{path}"


def _checked_text(text: str, settings: Settings) -> str:
    # Local servers sometimes require a one-character placeholder. Avoid
    # matching that placeholder inside every word in a normal reply.
    key = settings.api_key
    if key and (text.strip() == key or (len(key) >= 8 and key in text) or f"Bearer {key}" in text):
        raise LLMError("The model response contained credentials and was withheld.")
    return text


def parse_json_object(raw: str) -> dict:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise LLMError("The model did not return JSON.")
        value = json.loads(text[start : end + 1])
    if not isinstance(value, dict):
        raise LLMError("The model did not return a JSON object.")
    return value


async def chat_json(settings: Settings, system: str, user: str, max_tokens: int = 2500) -> dict:
    # A single shared retry for malformed or length-limited output. Never
    # concatenate fragments or send the rejected draft back as instructions.
    try:
        raw = await chat_text(settings, system, user, max_tokens=max_tokens, json_mode=True)
    except IncompleteOutput:
        correction = ("Output was cut short. Return compact complete JSON. Keep all required "
                      "items, identifiers, evidence and exceptions. Shorten the wording only.")
    else:
        try:
            return parse_json_object(raw)
        except (json.JSONDecodeError, LLMError):
            correction = "Return the JSON object only."
    raw = await chat_text(settings, system, user + "\n\n" + correction,
                          max_tokens=max_tokens, json_mode=False)
    try:
        return parse_json_object(raw)
    except json.JSONDecodeError as exc:
        raise LLMError("The model did not return JSON.") from exc


def _check_pause(trace: timing.GenerationTiming | None) -> None:
    if trace and (trace.total["unknown"] or trace.total["timeouts"]):
        raise LLMError("Generation paused after an interrupted request. No further requests were sent.")


async def _post(client, url, headers, payload):
    """Count every outbound attempt, including explicit format/rate-limit retries."""
    trace = timing.active.get()
    # An interruption can arrive while this task waits for Retry-After.
    _check_pause(trace)
    started = perf_counter()
    try:
        response = await client.post(url, headers=headers, json=payload)
    except (Exception, asyncio.CancelledError) as exc:
        if trace:
            trace.record(payload["messages"][0]["content"], started, error=exc)
        raise
    if trace:
        trace.record(payload["messages"][0]["content"], started, status=response.status_code)
    return response


async def chat_text(
    settings: Settings,
    system: str,
    user: str,
    max_tokens: int = 800,
    json_mode: bool = False,
) -> str:
    if not settings.api_key:
        raise LLMError("Set LLM_API_KEY to generate a study guide from your own files.")
    if len(user) > 48000:
        raise LLMError("The request would omit source text. Use a smaller set of materials.")
    trace = timing.active.get()
    _check_pause(trace)
    payload: dict = {
        "model": settings.model,
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    url = _model_url(settings, "chat/completions")
    headers = {"Authorization": f"Bearer {settings.api_key}"}
    try:
        async with _chat_client(settings) as client:
            response = await _post(client, url, headers, payload)
            if json_mode and response.status_code in (400, 422):
                payload.pop("response_format", None)
                response = await _post(client, url, headers, payload)
            elif response.status_code == 429:
                delay = response.headers.get("Retry-After", "1")
                if delay.isdigit() and len(delay) <= 2 and int(delay) <= 5:
                    await asyncio.sleep(int(delay))
                    response = await _post(client, url, headers, payload)
    except (httpx.TimeoutException, TimeoutError) as exc:
        raise LLMError("The model request timed out. Check provider usage before retrying.") from exc
    except httpx.HTTPError as exc:
        raise LLMError("The model endpoint could not be reached. Check LLM_BASE_URL.") from exc
    if response.status_code in (401, 403, 404):
        raise ConfigurationError(_public_http_error(response.status_code))
    if response.status_code >= 400:
        raise LLMError(_public_http_error(response.status_code))
    try:
        body = response.json()
        choice = body["choices"][0]
        if not isinstance(choice, dict):
            raise TypeError
        if choice.get("finish_reason") in ("length", "max_tokens"):
            if trace:
                trace.truncated(system)
            raise IncompleteOutput("The response reached its output limit.")
        content = choice["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("The model endpoint returned an unexpected response.") from exc
    if isinstance(content, list):
        if not all(isinstance(part, dict) and isinstance(part.get("text"), str) for part in content):
            raise LLMError("The model endpoint returned an unexpected content part.")
        content = "".join(part["text"] for part in content)
    if not isinstance(content, str) or not content.strip():
        raise LLMError("The model returned an empty response.")
    return _checked_text(content, settings)


async def transcribe(settings: Settings, filename: str, data: bytes, content_type: str) -> str:
    if not settings.api_key:
        raise LLMError("Set LLM_API_KEY to transcribe audio or video.")
    url = _model_url(settings, "audio/transcriptions")
    headers = {"Authorization": f"Bearer {settings.api_key}"}
    files = {"file": (filename or "audio.mp3", data, content_type or "application/octet-stream")}
    form = {"model": settings.transcribe_model}
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(url, headers=headers, data=form, files=files)
    except httpx.HTTPError as exc:
        raise LLMError("The transcription endpoint could not be reached.") from exc
    if response.status_code >= 400:
        raise LLMError(
            "This endpoint did not transcribe the file. Upload a .srt or .vtt transcript, "
            "or use a base URL that supports audio transcriptions."
        )
    try:
        body = response.json()
    except ValueError as exc:
        raise LLMError("The transcription endpoint returned an unexpected response.") from exc
    text = body.get("text") if isinstance(body, dict) else ""
    if not text or not str(text).strip():
        raise LLMError("The transcription was empty.")
    return _checked_text(str(text), settings)


def _public_http_error(status: int) -> str:
    if status in {401, 403}:
        return "The model rejected LLM_API_KEY. Check the key and the base URL."
    if status == 429:
        return "The model endpoint is rate limiting requests. Wait a moment and generate again."
    if status == 404:
        return "The chat completions path was not found. Check LLM_BASE_URL."
    return f"The model endpoint returned HTTP {status}."
