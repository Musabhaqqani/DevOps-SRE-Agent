import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class IncidentStateTransition(Base):
    """One recorded step of an Incident's status history (FR-023's "complete
    audit trail" requirement) — backs `state_history` on
    `GET /incidents/:id` (contracts/incidents-api.md). Append-only: rows are
    written by `orchestration/incident_workflow.py`, never edited."""

    __tablename__ = "incident_state_transitions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"))
    status: Mapped[str] = mapped_column(String)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
