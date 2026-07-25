import logging
import os
import re
import time
from typing import Any

import httpx

from app.tracing import tracer

logger = logging.getLogger("agents_service.gemini_client")

# gemini-flash-latest (-> gemini-3.6-flash) is the newest/most capable flash
# model, which means it's also the one this free-tier key's usage has
# concentrated on — and the one whose daily quota (RPD) actually ran out.
# gemini-flash-lite-latest is a separate, much-less-used quota bucket on the
# same key. Override via GEMINI_MODEL if a paid tier makes this moot.
DEFAULT_MODEL = "gemini-flash-lite-latest"
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 1.5
# Free-tier 429s are recoverable — Gemini reports exactly how long to wait
# (`error.details[].retryDelay`, e.g. "56s") — but only if we actually wait
# that long instead of retrying immediately into the same still-exhausted
# window. Capped so one incident can't stall the (single-threaded) worker
# indefinitely if the API ever reports something absurd.
RATE_LIMIT_DEFAULT_DELAY_SECONDS = 20.0
RATE_LIMIT_MAX_DELAY_SECONDS = 60.0
_RETRY_DELAY_RE = re.compile(r"([\d.]+)\s*s")


class GeminiClient:
    """Thin wrapper around Gemini's `generateContent` REST endpoint — the
    LLM backing `fixer.py`'s `GeminiFixGenerator`. Reads the key from
    `GEMINI_API_KEY` (never hardcode a key; rotate immediately if one is
    ever pasted somewhere it shouldn't be, e.g. chat/logs)."""

    def __init__(
        self, api_key: str | None = None, model: str | None = None, timeout: float = 30.0
    ) -> None:
        self._api_key = api_key or os.environ["GEMINI_API_KEY"]
        self._model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
        self._timeout = timeout

    def generate_text(self, prompt: str) -> str:
        # One parent span per logical Gen AI operation, not one per HTTP
        # attempt — HTTPXClientInstrumentor (app/tracing.py) already gives
        # each httpx.post() its own child span (method/URL/status/duration);
        # this span's job is the layer that auto-instrumentation can't see:
        # up to MAX_ATTEMPTS attempts plus real time.sleep() wall-clock spent
        # waiting out 429s, as one operation with GenAI semconv attributes.
        with tracer.start_as_current_span(
            "gemini.generate_content",
            attributes={
                "gen_ai.system": "gemini",
                "gen_ai.request.model": self._model,
                "gen_ai.operation.name": "generate_content",
            },
        ) as span:
            last_error: Exception | None = None
            for attempt in range(1, MAX_ATTEMPTS + 1):
                try:
                    response = httpx.post(
                        f"{API_BASE}/{self._model}:generateContent",
                        headers={
                            "Content-Type": "application/json",
                            "X-goog-api-key": self._api_key,
                        },
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            # Flash-tier "thinking" models can spend their entire
                            # token budget on invisible internal reasoning and
                            # return a response with no output text at all
                            # (finishReason STOP, empty content.parts). A small
                            # fixed budget caps that risk. NOTE: 0 is rejected
                            # with 400 INVALID_ARGUMENT by gemini-3.6-flash (the
                            # model `gemini-flash-latest` currently resolves to)
                            # — unlike older 2.x models, this tier can't fully
                            # disable thinking, only bound it.
                            "generationConfig": {"thinkingConfig": {"thinkingBudget": 128}},
                        },
                        timeout=self._timeout,
                    )
                    response.raise_for_status()
                    payload = response.json()
                    # Recorded before _extract_text() so usage is captured
                    # even on the "empty content parts" failure path below.
                    span.set_attributes(_usage_attributes(payload))
                    span.set_attribute(
                        "gen_ai.response.model", payload.get("modelVersion", self._model)
                    )
                    return _extract_text(payload)
                except httpx.HTTPStatusError as exc:
                    last_error = exc
                    span.record_exception(exc, escaped=False)
                    if attempt >= MAX_ATTEMPTS:
                        break
                    if exc.response.status_code == 429:
                        delay = _rate_limit_delay_seconds(exc.response)
                        span.add_event(
                            "gen_ai.rate_limited",
                            {"attempt_number": attempt, "retry_after_seconds": delay},
                        )
                        logger.warning(
                            "Gemini rate-limited (attempt %s/%s) — waiting %.0fs before retrying",
                            attempt,
                            MAX_ATTEMPTS,
                            delay,
                        )
                        time.sleep(delay)
                    else:
                        span.add_event("gen_ai.attempt_failed", {"attempt_number": attempt})
                        logger.warning(
                            "Gemini generate_text attempt %s/%s failed: %s",
                            attempt,
                            MAX_ATTEMPTS,
                            exc,
                        )
                        time.sleep(RETRY_BACKOFF_SECONDS)
                except (httpx.HTTPError, ValueError) as exc:
                    last_error = exc
                    span.record_exception(exc, escaped=False)
                    span.add_event("gen_ai.attempt_failed", {"attempt_number": attempt})
                    logger.warning(
                        "Gemini generate_text attempt %s/%s failed: %s", attempt, MAX_ATTEMPTS, exc
                    )
                    if attempt < MAX_ATTEMPTS:
                        time.sleep(RETRY_BACKOFF_SECONDS)
            raise last_error


def _rate_limit_delay_seconds(response: httpx.Response) -> float:
    """Reads how long Gemini itself says to wait before retrying a 429 —
    the `Retry-After` header if present, otherwise the `retryDelay` field
    in the JSON error body (e.g. `"56s"`) — falling back to a conservative
    default if neither is parseable."""
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return min(float(retry_after), RATE_LIMIT_MAX_DELAY_SECONDS)
        except ValueError:
            pass

    try:
        details = response.json().get("error", {}).get("details", [])
    except ValueError:
        details = []
    for detail in details:
        match = _RETRY_DELAY_RE.match(str(detail.get("retryDelay", "")))
        if match:
            return min(float(match.group(1)), RATE_LIMIT_MAX_DELAY_SECONDS)

    return RATE_LIMIT_DEFAULT_DELAY_SECONDS


def _extract_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError(f"Gemini response had no candidates: {payload}")
    parts = candidates[0].get("content", {}).get("parts") or []
    if not parts:
        raise ValueError(f"Gemini response had no content parts: {payload}")
    return "".join(part.get("text", "") for part in parts)


def _usage_attributes(payload: dict[str, Any]) -> dict[str, int]:
    """Gemini's generateContent response carries token counts in a
    top-level `usageMetadata` sibling of `candidates` — kept separate from
    `_extract_text()` so a missing/malformed `usageMetadata` never breaks
    text extraction, and vice versa."""
    usage = payload.get("usageMetadata") or {}
    attrs: dict[str, int] = {}
    if "promptTokenCount" in usage:
        attrs["gen_ai.usage.input_tokens"] = usage["promptTokenCount"]
    if "candidatesTokenCount" in usage:
        attrs["gen_ai.usage.output_tokens"] = usage["candidatesTokenCount"]
    if "thoughtsTokenCount" in usage:
        # Invisible-reasoning token accounting is Gemini-specific, not a
        # standard gen_ai.* semconv field — vendor-namespaced instead.
        attrs["gemini.usage.thoughts_tokens"] = usage["thoughtsTokenCount"]
    return attrs
