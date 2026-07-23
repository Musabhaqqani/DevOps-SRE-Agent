from datetime import datetime
from typing import Any

from app.integrations.signoz_client import SignozClient


class LogAgent:
    """Gathers log evidence for the incident's service/timeframe via
    `signoz_client.py` (FR-005)."""

    def __init__(self, signoz_client: SignozClient) -> None:
        self._signoz_client = signoz_client

    def gather_evidence(
        self, service: str, since: datetime, until: datetime
    ) -> list[dict[str, Any]]:
        return self._signoz_client.fetch_logs(service, since, until)
