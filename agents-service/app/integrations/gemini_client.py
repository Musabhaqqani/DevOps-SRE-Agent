import logging
import os
import time
from typing import Any

import httpx

logger = logging.getLogger("agents_service.gemini_client")

DEFAULT_MODEL = "gemini-flash-latest"
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
MAX_ATTEMPTS = 2
RETRY_BACKOFF_SECONDS = 1.5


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
        last_error: Exception | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = httpx.post(
                    f"{API_BASE}/{self._model}:generateContent",
                    headers={"Content-Type": "application/json", "X-goog-api-key": self._api_key},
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
                return _extract_text(response.json())
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                logger.warning(
                    "Gemini generate_text attempt %s/%s failed: %s", attempt, MAX_ATTEMPTS, exc
                )
                if attempt < MAX_ATTEMPTS:
                    time.sleep(RETRY_BACKOFF_SECONDS)
        raise last_error


def _extract_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError(f"Gemini response had no candidates: {payload}")
    parts = candidates[0].get("content", {}).get("parts") or []
    if not parts:
        raise ValueError(f"Gemini response had no content parts: {payload}")
    return "".join(part.get("text", "") for part in parts)
