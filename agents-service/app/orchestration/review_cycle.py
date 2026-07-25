from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.integrations.github_client import GitHubClient, RepoHandle
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.orchestration import incident_workflow
from app.tracing import tracer

DEFAULT_APPROVAL_RATIONALE = "Approved via the review UI."


class ReviewCycle:
    """Raises a PR for a sandbox-validated Fix Proposal, driving
    `validating -> pr_raised` (FR-014) — and records a human reviewer's
    approve/reject decision once one arrives (FR-015-FR-017), driving
    `pr_raised -> reviewed[-> deploying]`.

    The decision itself is no longer automated: for this demo/hackathon
    build there's no real GitHub to review against, so a person reviews and
    clicks approve/reject in this app's own "Pull Requests" tab (a mocked
    GitHub-style UI — see `scripts/local_fake_repo.py`) instead of an
    automated Reviewer Agent deciding synchronously. `approve()`/`reject()`
    below are exactly what that UI's buttons call. Never pushes to `base`
    directly; only ever opens/merges a PR against it (FR-024)."""

    def __init__(
        self,
        session: Session,
        github_client: GitHubClient,
        repo: RepoHandle,
        incident_history: IncidentHistoryRepository,
        base_branch: str = "main",
    ) -> None:
        self._session = session
        self._github_client = github_client
        self._repo = repo
        self._incident_history = incident_history
        self._base_branch = base_branch

    def raise_pr(self, incident: Incident, fix_proposal: FixProposal) -> PullRequest:
        with tracer.start_as_current_span(
            "review_cycle.raise_pr",
            attributes={
                "incident.id": str(incident.id),
                "fix_proposal.attempt_number": fix_proposal.attempt_number,
            },
        ) as span:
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
            span.set_attribute("pull_request.github_pr_number", pull_request.github_pr_number)
            return pull_request

    def approve(
        self, incident: Incident, pull_request: PullRequest, rationale: str | None = None
    ) -> str | None:
        """Records approval, writes the Knowledge Base entry (FR-017), and
        merges the PR (FR-024 — through the merge path, never a direct
        push). Returns the merge commit sha. Leaves the incident at
        `reviewed` — merging no longer implies deploying; a human decides
        separately whether to trigger a build (`start_build()`), so the
        incident sits at `reviewed` until they do."""
        incident_workflow.transition(incident, "reviewed")
        pull_request.review_decision = "approved"
        pull_request.review_rationale = rationale or DEFAULT_APPROVAL_RATIONALE

        self._incident_history.record_outcome(
            incident, summary=incident.root_cause_summary or "", outcome="approved"
        )
        merge_sha = self._github_client.merge_pull_request(
            self._repo, pull_request.github_pr_number
        )
        pull_request.merged_at = datetime.now(UTC)
        return merge_sha

    def start_build(self, incident: Incident) -> None:
        """A human clicking "Trigger build" in the review UI, once the PR is
        already merged (`reviewed`) — separate from `approve()` so merging a
        fix and deploying it are two distinct, explicit human decisions
        rather than one action doing both."""
        incident_workflow.transition(incident, "deploying")

    def reject(self, incident: Incident, pull_request: PullRequest, feedback_notes: str) -> None:
        """Records rejection with the reviewer's feedback (FR-016). Does not
        touch `attempt_count`/escalation or generate a revised fix — that's
        `IncidentCycle.retry_after_rejection()`'s job, run asynchronously by
        the worker off the `pr_rejected` event this call's caller publishes,
        so this stays a fast, synchronous DB write."""
        incident_workflow.transition(incident, "reviewed")
        pull_request.review_decision = "rejected"
        pull_request.review_rationale = feedback_notes
        pull_request.feedback_notes = feedback_notes

    def _pr_body(self, incident: Incident, fix_proposal: FixProposal) -> str:
        return (
            f"## Incident `{incident.id}`\n\n"
            f"**Service**: {incident.service}\n\n"
            f"**Root cause**: {incident.root_cause_summary or 'n/a'}\n\n"
            f"**Attempt**: {fix_proposal.attempt_number}\n\n"
            "Validated in an isolated sandbox — the original failure no longer "
            "reproduces and the full test suite passes."
        )
