from datetime import UTC, datetime

from app.integrations.signoz_client import SignozClient

# Shape confirmed live against a real SigNoz v0.129.0 instance's
# POST /api/v5/query_range (raw builder query over the logs signal) —
# not guessed from the Go struct definitions.
REAL_QUERY_RANGE_RESPONSE = {
    "status": "success",
    "data": {
        "type": "raw",
        "data": {
            "results": [
                {
                    "queryName": "A",
                    "rows": [
                        {
                            "timestamp": "2026-07-24T15:00:09.278Z",
                            "data": {
                                "body": (
                                    "Failed to change status: invalid input syntax "
                                    'for type uuid: "not-a-valid-uuid"'
                                ),
                                "severity_text": "ERROR",
                                "resources_string": {
                                    "service.name": "video-streaming-app-backend"
                                },
                                "attributes_string": {
                                    "trace": (
                                        "NeonDbError: invalid input syntax for type uuid\n"
                                        "    at authorizeRoute.js:148:18"
                                    )
                                },
                            },
                        }
                    ],
                }
            ]
        },
    },
}


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_fetch_logs_posts_a_raw_builder_query_and_maps_the_real_response_shape(monkeypatch):
    captured = {}

    def fake_post(url, json, headers, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return FakeResponse(REAL_QUERY_RANGE_RESPONSE)

    monkeypatch.setattr("app.integrations.signoz_client.httpx.post", fake_post)

    client = SignozClient(base_url="http://signoz:8080", api_token="test-key")
    logs = client.fetch_logs(
        "video-streaming-app-backend",
        since=datetime(2026, 7, 24, 14, 30, tzinfo=UTC),
        until=datetime(2026, 7, 24, 15, 0, tzinfo=UTC),
    )

    assert captured["url"] == "http://signoz:8080/api/v5/query_range"
    assert captured["headers"] == {"SIGNOZ-API-KEY": "test-key"}
    assert captured["json"]["requestType"] == "raw"
    query_spec = captured["json"]["compositeQuery"]["queries"][0]["spec"]
    assert query_spec["signal"] == "logs"
    assert query_spec["filter"]["expression"] == "service.name = 'video-streaming-app-backend'"

    assert logs == [
        {
            "timestamp": "2026-07-24T15:00:09.278Z",
            "severity": "error",
            "service": "video-streaming-app-backend",
            "message": (
                "Failed to change status: invalid input syntax for type uuid: "
                '"not-a-valid-uuid"'
            ),
            "trace": (
                "NeonDbError: invalid input syntax for type uuid\n"
                "    at authorizeRoute.js:148:18"
            ),
        }
    ]


def test_fetch_logs_escapes_single_quotes_in_the_service_name(monkeypatch):
    captured = {}

    def fake_post(url, json, headers, timeout):
        captured["json"] = json
        return FakeResponse({"data": {"data": {"results": []}}})

    monkeypatch.setattr("app.integrations.signoz_client.httpx.post", fake_post)

    client = SignozClient(base_url="http://signoz:8080")
    client.fetch_logs(
        "o'brien-service",
        since=datetime(2026, 1, 1, tzinfo=UTC),
        until=datetime(2026, 1, 2, tzinfo=UTC),
    )

    expression = captured["json"]["compositeQuery"]["queries"][0]["spec"]["filter"]["expression"]
    assert expression == "service.name = 'o''brien-service'"


def test_fetch_logs_returns_empty_list_when_no_results(monkeypatch):
    def fake_post(url, json, headers, timeout):
        return FakeResponse({"data": {"data": {"results": []}}})

    monkeypatch.setattr("app.integrations.signoz_client.httpx.post", fake_post)

    client = SignozClient(base_url="http://signoz:8080")
    logs = client.fetch_logs(
        "video-streaming-app-backend",
        since=datetime(2026, 1, 1, tzinfo=UTC),
        until=datetime(2026, 1, 2, tzinfo=UTC),
    )

    assert logs == []
