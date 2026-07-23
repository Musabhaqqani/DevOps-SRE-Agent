import os
from typing import Any

import httpx

DEFAULT_MODEL = "gemini-flash-latest"
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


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
        response = httpx.post(
            f"{API_BASE}/{self._model}:generateContent",
            headers={"Content-Type": "application/json", "X-goog-api-key": self._api_key},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=self._timeout,
        )
        response.raise_for_status()
        return _extract_text(response.json())


def _extract_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError(f"Gemini response had no candidates: {payload}")
    parts = candidates[0].get("content", {}).get("parts") or []
    if not parts:
        raise ValueError(f"Gemini response had no content parts: {payload}")
    return "".join(part.get("text", "") for part in parts)
