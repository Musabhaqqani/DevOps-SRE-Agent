import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PullRequest(Base):
    """The git PR opened for a validated Fix Proposal (data-model.md; FR-014-FR-017)."""

    __tablename__ = "pull_requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    fix_proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fix_proposals.id"))
    github_pr_number: Mapped[int] = mapped_column(Integer)
    github_pr_url: Mapped[str] = mapped_column(String)
    review_decision: Mapped[str | None] = mapped_column(String, nullable=True)
    review_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    merged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
