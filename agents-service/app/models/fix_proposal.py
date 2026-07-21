import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class FixProposal(Base):
    """One candidate code change for an Incident (data-model.md; FR-009-FR-011)."""

    __tablename__ = "fix_proposals"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"))
    attempt_number: Mapped[int] = mapped_column(Integer)
    diff: Mapped[str] = mapped_column(Text)
    sandbox_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sandboxes.id"))
    validation_result: Mapped[str] = mapped_column(String, default="pending")
    validation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
