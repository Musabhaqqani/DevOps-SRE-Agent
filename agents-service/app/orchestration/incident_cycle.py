from typing import Protocol

from sqlalchemy.orm import Session

from app.agents.fixer import FixerOrchestrator
from app.agents.watchdog import WatchDogAgent
from app.integrations.notifier import OnCallNotifier
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow
from app.orchestration.review_cycle import ReviewCycle
from app.sandbox.validator import SandboxHandle, SandboxValidator

MAX_ATTEMPTS = 3


class SandboxFactory(Protocol):
    """Provisions/tears down the sandbox each fix attempt is validated in. A
    real implementation wraps `sandbox/provisioner.py`'s Docker-backed
    provisioner; tests substitute a fake so the retry/escalation loop is
    verifiable without a Docker daemon (Constitution Principle II)."""

    def provision(self, incident: Incident) -> tuple[Sandbox, SandboxHandle]: ...

    def tear_down(self, sandbox: Sandbox) -> None: ...


class IncidentCycle:
    """Drives one incident from `received` through RCA, the Fixer, sandbox
    validation, and — once `review_cycle` is supplied — the PR/review step,
    to either a merged-and-deploying PR or escalation. Sandbox-validation
    failures (FR-012) and reviewer rejections (FR-016) share a single
    3-attempt cap (FR-013, data-model.md), and escalation fires the on-call
    notification (FR-025).

    `review_cycle` is optional so this class still serves User Story 1 alone
    (stops at `validating` on a pass, exactly as before) without requiring
    User Story 2's PR/GitHub wiring to exist."""

    def __init__(
        self,
        session: Session,
        fixer: FixerOrchestrator,
        validator: SandboxValidator,
        sandbox_factory: SandboxFactory,
        review_cycle: ReviewCycle | None = None,
        watchdog: WatchDogAgent | None = None,
        notifier: OnCallNotifier | None = None,
        repro_command: str = "npm test",
    ) -> None:
        self._session = session
        self._fixer = fixer
        self._validator = validator
        self._sandbox_factory = sandbox_factory
        self._review_cycle = review_cycle
        self._watchdog = watchdog
        self._notifier = notifier or OnCallNotifier()
        self._repro_command = repro_command

    def run(self, incident: Incident) -> FixProposal | PullRequest:
        incident_workflow.transition(incident, "analyzing")
        analysis = self._fixer.analyze(incident)
        incident.root_cause_summary = analysis.summary
        incident.evidence = analysis.evidence
        incident_workflow.transition(incident, "fix_proposed")

        previous_notes: str | None = None

        while True:
            attempt_number = incident.attempt_count + 1
            sandbox, handle = self._sandbox_factory.provision(incident)
            self._session.add(sandbox)
            self._session.flush()

            fix_proposal = self._fixer.propose_fix(
                incident,
                analysis,
                sandbox_id=sandbox.id,
                attempt_number=attempt_number,
                previous_attempt_notes=previous_notes,
                sandbox_handle=handle,
            )
            self._session.add(fix_proposal)
            self._session.flush()

            incident_workflow.transition(incident, "validating")

            outcome = self._validator.validate(handle, fix_proposal.diff, self._repro_command)
            fix_proposal.validation_result = outcome.validation_result
            fix_proposal.validation_notes = outcome.validation_notes
            self._sandbox_factory.tear_down(sandbox)

            if outcome.validation_result != "passed":
                if not self._register_failure(incident):
                    return fix_proposal
                previous_notes = outcome.validation_notes
                incident_workflow.transition(incident, "fix_proposed")
                continue

            if self._review_cycle is None:
                return fix_proposal

            pull_request = self._review_cycle.raise_and_review(incident, fix_proposal)
            if pull_request.review_decision == "approved":
                if self._watchdog is not None:
                    self._watchdog.deploy(incident, pull_request)
                return pull_request

            if not self._register_failure(incident):
                return pull_request
            previous_notes = pull_request.feedback_notes
            incident_workflow.transition(incident, "fix_proposed")

    def _register_failure(self, incident: Incident) -> bool:
        """Increments the shared attempt counter (sandbox failures + reviewer
        rejections, FR-013) and escalates once the cap is reached. Returns
        whether another attempt may proceed."""
        incident.attempt_count += 1
        if incident.attempt_count >= MAX_ATTEMPTS:
            incident_workflow.transition(incident, "escalated")
            self._notifier.notify_escalated(incident)
            return False
        return True
