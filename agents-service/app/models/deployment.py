import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Deployment(Base):
    """One pipeline run deploying an approved Fix Proposal to dev
    (data-model.md; FR-018-FR-021)."""

    __tablename__ = "deployments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pull_request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pull_requests.id"))
    github_actions_run_id: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="running")
    failure_classification: Mapped[str | None] = mapped_column(String, nullable=True)
    # The merge commit deployed by this run — lets a code-caused failure
    # (FR-020) re-provision a sandbox against the exact commit that's live in
    # dev, without needing a second GitHub API round-trip at failure time.
    source_commit: Mapped[str | None] = mapped_column(String, nullable=True)
    # Mocked CI/CD stage-by-stage progress (the "CloudBees-style" build
    # pipeline UI) — a list of {name, label, status, started_at,
    # completed_at}, written incrementally by DevOpsPipelineSimulator so the
    # UI can poll and show it running live. This is a demo-scope stand-in for
    # a real GitHub Actions run (no such run exists for this repo yet).
    pipeline_stages: Mapped[list | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
