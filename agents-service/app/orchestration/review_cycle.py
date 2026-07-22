from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.agents.reviewer import ReviewerAgent
from app.integrations.github_client import GitHubClient, RepoHandle
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.orchestration import incident_workflow


class ReviewCycle:
    """Raises a PR for a sandbox-validated Fix Proposal and runs it through
    the Reviewer Agent (FR-014-FR-017): opens the PR with the incident's root
    cause + evidence, records the review decision, and on approval writes the
    Knowledge Base entry and merges it — driving the
    `validating -> pr_raised -> reviewed[-> deploying]` transitions. Never
    pushes to `base` directly; only ever opens/merges a PR against it
    (FR-024)."""

    def __init__(
        self,
        session: Session,
        github_client: GitHubClient,
        repo: RepoHandle,
        reviewer: ReviewerAgent,
        incident_history: IncidentHistoryRepository,
        base_branch: str = "main",
    ) -> None:
        self._session = session
        self._github_client = github_client
        self._repo = repo
        self._reviewer = reviewer
        self._incident_history = incident_history
        self._base_branch = base_branch

    def raise_and_review(self, incident: Incident, fix_proposal: FixProposal) -> PullRequest:
        pr_info = self._github_client.open_pull_request(
            self._repo,
            head=f"agents-service/incident-{incident.id}-attempt-{fix_proposal.attempt_number}",
            base=self._base_branch,
            title=f"[agents] Fix for {incident.service} (incident {incident.id})",
            body=self._pr_body(incident, fix_proposal),
        )
        pull_request = PullRequest(
            fix_proposal_id=fix_proposal.id,
            github_pr_number=pr_info.number,
            github_pr_url=pr_info.url,
        )
        self._session.add(pull_request)
        self._session.flush()
        incident_workflow.transition(incident, "pr_raised")

        decision = self._reviewer.review(incident, fix_proposal)
        pull_request.review_decision = "approved" if decision.approved else "rejected"
        pull_request.review_rationale = decision.rationale
        if not decision.approved:
            pull_request.feedback_notes = decision.rationale
        incident_workflow.transition(incident, "reviewed")

        if decision.approved:
            self._incident_history.record_outcome(
                incident, summary=incident.root_cause_summary or "", outcome="approved"
            )
            self._github_client.merge_pull_request(self._repo, pull_request.github_pr_number)
            pull_request.merged_at = datetime.now(UTC)
            incident_workflow.transition(incident, "deploying")

        return pull_request

    def _pr_body(self, incident: Incident, fix_proposal: FixProposal) -> str:
        return (
            f"## Incident `{incident.id}`\n\n"
            f"**Service**: {incident.service}\n\n"
            f"**Root cause**: {incident.root_cause_summary or 'n/a'}\n\n"
            f"**Attempt**: {fix_proposal.attempt_number}\n\n"
            "Validated in an isolated sandbox — the original failure no longer "
            "reproduces and the full test suite passes."
        )
