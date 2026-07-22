import logging

from app.models.incident import Incident

logger = logging.getLogger("agents_service.notifier")


class OnCallNotifier:
    """Notifies the designated human/on-call channel when an incident is
    created and again whenever one is escalated (FR-025). Emits a
    structured log line correlated by `incident_id` — the concrete
    channel (Slack/email/pager) is an operational integration point layered
    on top of this without changing call sites."""

    def notify_created(self, incident: Incident) -> None:
        logger.info(
            "incident.created", extra={"incident_id": str(incident.id), "service": incident.service}
        )

    def notify_escalated(self, incident: Incident) -> None:
        logger.warning(
            "incident.escalated",
            extra={
                "incident_id": str(incident.id),
                "service": incident.service,
                "attempt_count": incident.attempt_count,
                "root_cause_summary": incident.root_cause_summary,
            },
        )
