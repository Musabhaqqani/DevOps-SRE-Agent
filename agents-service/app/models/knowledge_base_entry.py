import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class KnowledgeBaseEntry(Base):
    """A node in the Graphify-backed graph (data-model.md; FR-026). Indexes the
    incident-history nodes this feature writes on top of Graphify's own
    codebase-structure graph, so Postgres-side queries can join against
    Incident/Fix Proposal without round-tripping through the graph store."""

    __tablename__ = "knowledge_base_entries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    graph_node_ref: Mapped[str] = mapped_column(String)
    entry_type: Mapped[str] = mapped_column(String)
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id"), nullable=True
    )
    summary: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
