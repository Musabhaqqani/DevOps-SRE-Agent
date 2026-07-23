import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.incident_state_transition import IncidentStateTransition

INCIDENT_STATUSES = (
    "received",
    "analyzing",
    "fix_proposed",
    "validating",
    "pr_raised",
    "reviewed",
    "deploying",
    "resolved",
    "escalated",
)


class Incident(Base):
    """The central tracked record for one detected failure (data-model.md)."""

    __tablename__ = "incidents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    status: Mapped[str] = mapped_column(String, default="received")
    service: Mapped[str] = mapped_column(String)
    root_cause_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The raw RCA evidence (logs, code/dependency context, similar prior
    # incidents) `root_cause_summary` was derived from — persisted so the UI
    # can show the actual error, not just the aggregate summary sentence
    # (Constitution Principle III: never show more/less than the backend can
    # substantiate).
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
    state_transitions: Mapped[list[IncidentStateTransition]] = relationship(
        "IncidentStateTransition",
        order_by=IncidentStateTransition.at,
        cascade="all, delete-orphan",
    )
