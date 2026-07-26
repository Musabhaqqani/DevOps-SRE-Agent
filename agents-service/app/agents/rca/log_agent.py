from datetime import datetime
from typing import Any

from app.integrations.signoz_client import SignozClient
from app.tracing import tracer


class LogAgent:
    """Gathers log evidence for the incident's service/timeframe via
    `signoz_client.py` (FR-005)."""

    def __init__(self, signoz_client: SignozClient) -> None:
        self._signoz_client = signoz_client

    def gather_evidence(
        self, service: str, since: datetime, until: datetime
    ) -> list[dict[str, Any]]:
        with tracer.start_as_current_span(
            "rca.log_agent.gather_evidence",
            attributes={
                "incident.service": service,
                "evidence.window.since": since.isoformat(),
                "evidence.window.until": until.isoformat(),
            },
        ):
            return self._signoz_client.fetch_logs(service, since, until)
