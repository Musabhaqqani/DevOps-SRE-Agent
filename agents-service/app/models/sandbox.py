import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Sandbox(Base):
    """An isolated, disposable working copy of the codebase for one Incident
    (data-model.md; FR-004)."""

    __tablename__ = "sandboxes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"))
    container_ref: Mapped[str] = mapped_column(String)
    source_commit: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="provisioning")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    torn_down_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
