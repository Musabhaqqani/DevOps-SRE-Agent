from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.models.knowledge_base_entry import KnowledgeBaseEntry


class IncidentHistoryRepository:
    """Reads and writes `incident_history` Knowledge Base Entries — reuse in
    RCA (FR-008, feeds SC-005) and the write-on-approval record (FR-017)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def similar_incidents(self, service: str, limit: int = 5) -> list[KnowledgeBaseEntry]:
        stmt = (
            select(KnowledgeBaseEntry)
            .join(Incident, KnowledgeBaseEntry.incident_id == Incident.id)
            .where(KnowledgeBaseEntry.entry_type == "incident_history", Incident.service == service)
            .order_by(KnowledgeBaseEntry.created_at.desc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt))

    def record_outcome(
        self, incident: Incident, summary: str, outcome: str, graph_node_ref: str | None = None
    ) -> KnowledgeBaseEntry:
        """Writes the confirmed root cause, fix, and outcome as a new
        `incident_history` entry (FR-017) — called on Reviewer approval so
        future, similar incidents can retrieve and reuse it (SC-005)."""
        entry = KnowledgeBaseEntry(
            graph_node_ref=graph_node_ref or f"incident:{incident.id}",
            entry_type="incident_history",
            incident_id=incident.id,
            summary=summary,
            outcome=outcome,
        )
        self._session.add(entry)
        self._session.flush()
        return entry
