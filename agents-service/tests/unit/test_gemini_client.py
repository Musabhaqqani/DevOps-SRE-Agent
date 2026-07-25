import httpx
import pytest
from app.integrations.gemini_client import (
    RATE_LIMIT_MAX_DELAY_SECONDS,
    GeminiClient,
    _usage_attributes,
)

VALID_RESPONSE = {"candidates": [{"content": {"parts": [{"text": "the diff"}]}}]}


def _response(status_code, json_body=None, headers=None):
    request = httpx.Request("POST", "https://example.test")
    return httpx.Response(status_code, json=json_body, headers=headers or {}, request=request)


@pytest.fixture(autouse=True)
def _no_real_sleeping(monkeypatch):
    slept = []
    monkeypatch.setattr("app.integrations.gemini_client.time.sleep", lambda s: slept.append(s))
    return slept


@pytest.fixture(autouse=True)
def _api_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")


def test_returns_text_on_a_clean_first_response(monkeypatch):
    monkeypatch.setattr("httpx.post", lambda *a, **k: _response(200, VALID_RESPONSE))

    assert GeminiClient().generate_text("prompt") == "the diff"


def test_a_429_retries_after_waiting_the_reported_retry_delay(monkeypatch, _no_real_sleeping):
    calls = {"count": 0}

    def fake_post(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return _response(
                429,
                {
                    "error": {
                        "details": [
                            {
                                "@type": "type.googleapis.com/google.rpc.RetryInfo",
                                "retryDelay": "12s",
                            }
                        ]
                    }
                },
            )
        return _response(200, VALID_RESPONSE)

    monkeypatch.setattr("httpx.post", fake_post)

    result = GeminiClient().generate_text("prompt")

    assert result == "the diff"
    assert calls["count"] == 2
    assert _no_real_sleeping == [12.0]


def test_a_429_honors_a_retry_after_header_over_the_body(monkeypatch, _no_real_sleeping):
    calls = {"count": 0}

    def fake_post(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return _response(429, {"error": {"details": []}}, headers={"Retry-After": "5"})
        return _response(200, VALID_RESPONSE)

    monkeypatch.setattr("httpx.post", fake_post)

    GeminiClient().generate_text("prompt")

    assert _no_real_sleeping == [5.0]


def test_a_429_with_no_parseable_delay_falls_back_to_a_conservative_default(
    monkeypatch, _no_real_sleeping
):
    calls = {"count": 0}

    def fake_post(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return _response(429, {"error": {}})
        return _response(200, VALID_RESPONSE)

    monkeypatch.setattr("httpx.post", fake_post)

    GeminiClient().generate_text("prompt")

    assert _no_real_sleeping == [20.0]


def test_an_absurdly_long_retry_delay_is_capped(monkeypatch, _no_real_sleeping):
    calls = {"count": 0}

    def fake_post(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return _response(
                429, {"error": {"details": [{"retryDelay": "999s"}]}}
            )
        return _response(200, VALID_RESPONSE)

    monkeypatch.setattr("httpx.post", fake_post)

    GeminiClient().generate_text("prompt")

    assert _no_real_sleeping == [RATE_LIMIT_MAX_DELAY_SECONDS]


def test_exhausting_every_attempt_on_repeated_429s_raises_the_last_error(
    monkeypatch, _no_real_sleeping
):
    monkeypatch.setattr(
        "httpx.post", lambda *a, **k: _response(429, {"error": {"details": []}})
    )

    with pytest.raises(httpx.HTTPStatusError):
        GeminiClient().generate_text("prompt")

    # 3 attempts total (MAX_ATTEMPTS) means 2 waits, not 3 — no wasted sleep
    # after the final, un-retried failure.
    assert len(_no_real_sleeping) == 2


def test_a_non_429_http_error_retries_with_the_short_flat_backoff_not_the_rate_limit_one(
    monkeypatch, _no_real_sleeping
):
    calls = {"count": 0}

    def fake_post(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return _response(500, {"error": "server error"})
        return _response(200, VALID_RESPONSE)

    monkeypatch.setattr("httpx.post", fake_post)

    GeminiClient().generate_text("prompt")

    assert _no_real_sleeping == [1.5]


def test_an_empty_content_response_is_retried_like_any_other_failure(
    monkeypatch, _no_real_sleeping
):
    calls = {"count": 0}

    def fake_post(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return _response(200, {"candidates": [{"content": {}}]})
        return _response(200, VALID_RESPONSE)

    monkeypatch.setattr("httpx.post", fake_post)

    assert GeminiClient().generate_text("prompt") == "the diff"
    assert calls["count"] == 2


def test_usage_metadata_is_extracted_from_a_successful_response():
    payload = {
        "candidates": [{"content": {"parts": [{"text": "the diff"}]}}],
        "usageMetadata": {
            "promptTokenCount": 120,
            "candidatesTokenCount": 45,
            "thoughtsTokenCount": 30,
        },
    }

    assert _usage_attributes(payload) == {
        "gen_ai.usage.input_tokens": 120,
        "gen_ai.usage.output_tokens": 45,
        "gemini.usage.thoughts_tokens": 30,
    }


def test_usage_metadata_extraction_tolerates_a_missing_field():
    assert _usage_attributes({"candidates": []}) == {}
