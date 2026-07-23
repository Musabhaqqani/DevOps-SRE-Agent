from dataclasses import dataclass
from typing import Protocol

from app.models.fix_proposal import FixProposal
from app.models.incident import Incident


@dataclass
class ReviewDecision:
    approved: bool
    rationale: str


class ReviewStrategy(Protocol):
    """Evaluates an open PR and decides approve/reject with rationale
    (FR-015). The real implementation is an LLM call; kept pluggable so the
    Reviewer Agent's orchestration is testable deterministically without one
    (Constitution Principle II), same rationale as `fixer.py`'s
    `FixGenerator`."""

    def review(self, incident: Incident, fix_proposal: FixProposal) -> ReviewDecision: ...


class HeuristicReviewStrategy:
    """Placeholder `ReviewStrategy` used until a real LLM-backed
    implementation is wired in — no LLM provider is a dependency of this
    service yet. Approves any fix whose `validation_result` is `passed`,
    since sandbox validation (FR-010, FR-011) already confirmed the original
    failure no longer reproduces and the full test suite is green; a real
    reviewer would additionally weigh style/scope/security concerns via an
    LLM call."""

    def review(self, incident: Incident, fix_proposal: FixProposal) -> ReviewDecision:
        if fix_proposal.validation_result != "passed":
            return ReviewDecision(
                approved=False,
                rationale=(
                    f"Fix Proposal attempt {fix_proposal.attempt_number} has "
                    f"validation_result={fix_proposal.validation_result!r}, not 'passed'."
                ),
            )
        return ReviewDecision(
            approved=True,
            rationale=(
                "Sandbox validation confirmed the original failure no longer reproduces "
                "and the full test suite passes."
            ),
        )


class ReviewerAgent:
    """Evaluates an open PR for a validated Fix Proposal and records an
    approve/reject decision with written rationale (FR-015)."""

    def __init__(self, strategy: ReviewStrategy | None = None) -> None:
        self._strategy = strategy or HeuristicReviewStrategy()

    def review(self, incident: Incident, fix_proposal: FixProposal) -> ReviewDecision:
        return self._strategy.review(incident, fix_proposal)
