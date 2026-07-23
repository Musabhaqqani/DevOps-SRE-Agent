import os
from datetime import datetime
from typing import Any

import httpx


class SignozClient:
    """Retrieves log evidence for the Log Agent's RCA input (FR-005) from
    SigNoz's query API."""

    def __init__(self, base_url: str | None = None, timeout: float = 10.0) -> None:
        self._base_url = (base_url or os.environ.get("SIGNOZ_API_URL", "http://localhost:3301")).rstrip("/")
        self._timeout = timeout

    def fetch_logs(self, service: str, since: datetime, until: datetime) -> list[dict[str, Any]]:
        response = httpx.get(
            f"{self._base_url}/api/v1/logs",
            params={"service": service, "start": since.isoformat(), "end": until.isoformat()},
            timeout=self._timeout,
        )
        response.raise_for_status()
        return response.json().get("logs", [])
