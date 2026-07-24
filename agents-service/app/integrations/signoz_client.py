import os
from datetime import datetime
from typing import Any

import httpx


class SignozClient:
    """Retrieves log evidence for the Log Agent's RCA input (FR-005) from
    SigNoz's query API: a "raw" builder query over the logs signal via
    `POST /api/v5/query_range`, authenticated with a service account API key
    (see QUICKSTART.md for how `SIGNOZ_API_TOKEN` is provisioned)."""

    def __init__(
        self,
        base_url: str | None = None,
        api_token: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._base_url = (base_url or os.environ.get("SIGNOZ_API_URL", "http://localhost:8080")).rstrip("/")
        self._api_token = api_token or os.environ.get("SIGNOZ_API_TOKEN")
        self._timeout = timeout

    def fetch_logs(self, service: str, since: datetime, until: datetime) -> list[dict[str, Any]]:
        headers = {"SIGNOZ-API-KEY": self._api_token} if self._api_token else {}
        # `service` is always our own OTEL_SERVICE_NAME constant, never
        # user input, but escape defensively since it's interpolated into
        # SigNoz's filter expression DSL.
        escaped_service = service.replace("'", "''")
        response = httpx.post(
            f"{self._base_url}/api/v5/query_range",
            json={
                "start": int(since.timestamp() * 1000),
                "end": int(until.timestamp() * 1000),
                "requestType": "raw",
                "compositeQuery": {
                    "queries": [
                        {
                            "type": "builder_query",
                            "spec": {
                                "name": "A",
                                "signal": "logs",
                                "filter": {"expression": f"service.name = '{escaped_service}'"},
                                "order": [{"key": {"name": "timestamp"}, "direction": "desc"}],
                                "limit": 100,
                            },
                        }
                    ]
                },
            },
            headers=headers,
            timeout=self._timeout,
        )
        response.raise_for_status()
        results = response.json().get("data", {}).get("data", {}).get("results", [])
        rows = results[0].get("rows", []) if results else []
        return [self._to_log_entry(row) for row in rows]

    @staticmethod
    def _to_log_entry(row: dict[str, Any]) -> dict[str, Any]:
        data = row.get("data", {})
        entry = {
            "timestamp": row.get("timestamp"),
            "severity": (data.get("severity_text") or "").lower(),
            "service": data.get("resources_string", {}).get("service.name", ""),
            "message": data.get("body", ""),
        }
        trace = data.get("attributes_string", {}).get("trace")
        if trace:
            entry["trace"] = trace
        return entry
