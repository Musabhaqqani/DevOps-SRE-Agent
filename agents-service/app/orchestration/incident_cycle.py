from typing import Protocol

from sqlalchemy.orm import Session

from app.agents.fixer import FixerOrchestrator, RootCauseAnalysis
from app.integrations.notifier import OnCallNotifier
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow
from app.orchestration.review_cycle import ReviewCycle
from app.sandbox.validator import SandboxHandle, SandboxValidator
from app.tracing import tracer

MAX_ATTEMPTS = 3


class SandboxFactory(Protocol):
    """Provisions/tears down the sandbox each fix attempt is validated in. A
    real implementation wraps `sandbox/provisioner.py`'s Docker-backed
    provisioner; tests substitute a fake so the retry/escalation loop is
    verifiable without a Docker daemon (Constitution Principle II)."""

    def provision(self, incident: Incident) -> tuple[Sandbox, SandboxHandle]: ...

    def tear_down(self, sandbox: Sandbox) -> None: ...


class IncidentCycle:
    """Drives one incident from `received` through RCA, the Fixer, and
    sandbox validation, to either a raised PR (waiting on a human review
    decision — see `review_cycle.py`) or escalation. Sandbox-validation
    failures (FR-012) and reviewer rejections (FR-016, via
    `retry_after_rejection`) share a single 3-attempt cap (FR-013,
    data-model.md), and escalation fires the on-call notification (FR-025).

    Stops at `pr_raised` once `review_cycle` is supplied and a fix passes —
    it does not merge or deploy itself. That only happens once a human
    approves via the review UI (`app/api/pull_requests.py`), which is a
    deliberate scope boundary, not a missing step: `review_cycle` is
    optional so this class still serves User Story 1 alone (stops at
    `validating` on a pass) without requiring the PR/GitHub wiring at all."""

    def __init__(
        self,
        session: Session,
        fixer: FixerOrchestrator,
        validator: SandboxValidator,
        sandbox_factory: SandboxFactory,
        review_cycle: ReviewCycle | None = None,
        notifier: OnCallNotifier | None = None,
        repro_command: str = "npm test",
    ) -> None:
        self._session = session
        self._fixer = fixer
        self._validator = validator
        self._sandbox_factory = sandbox_factory
        self._review_cycle = review_cycle
        self._notifier = notifier or OnCallNotifier()
        self._repro_command = repro_command

    def run(self, incident: Incident) -> FixProposal | PullRequest:
        with tracer.start_as_current_span(
            "incident_cycle.run",
            attributes={"incident.id": str(incident.id), "incident.service": incident.service},
        ):
            incident_workflow.transition(incident, "analyzing")
            analysis = self._fixer.analyze(incident)
            incident.root_cause_summary = analysis.summary
            incident.evidence = analysis.evidence
            incident_workflow.transition(incident, "fix_proposed")
            return self._run_attempt_loop(incident, analysis, previous_notes=None)

    def retry_after_rejection(
        self, incident: Incident, feedback_notes: str
    ) -> FixProposal | PullRequest | None:
        """Called after a human rejects a PR (FR-016): counts the rejection
        against the shared attempt cap, and — if attempts remain — produces
        a revised Fix Proposal using the reviewer's feedback and runs it
        through sandbox validation again, exactly like a sandbox-validation
        failure would. Returns `None` if this rejection exhausted the cap
        (the incident is now `escalated`; there's nothing further to run)."""
        with tracer.start_as_current_span(
            "incident_cycle.retry_after_rejection",
            attributes={"incident.id": str(incident.id), "incident.service": incident.service},
        ):
            if not self._register_failure(incident):
                return None
            incident_workflow.transition(incident, "fix_proposed")
            analysis = RootCauseAnalysis(
                summary=incident.root_cause_summary or "", evidence=incident.evidence or {}
            )
            return self._run_attempt_loop(incident, analysis, feedback_notes)

    def _run_attempt_loop(
        self, incident: Incident, analysis: RootCauseAnalysis, previous_notes: str | None
    ) -> FixProposal | PullRequest:
        while True:
            attempt_number = incident.attempt_count + 1
            with tracer.start_as_current_span(
                "incident_cycle.attempt",
                attributes={
                    "incident.id": str(incident.id),
                    "incident_cycle.attempt_number": attempt_number,
                },
            ) as span:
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
                span.set_attribute("incident_cycle.validation_result", outcome.validation_result)
                self._sandbox_factory.tear_down(sandbox)

                if outcome.validation_result != "passed":
                    if not self._register_failure(incident):
                        return fix_proposal
                    previous_notes = outcome.validation_notes
                    incident_workflow.transition(incident, "fix_proposed")
                    continue

                if self._review_cycle is None:
                    return fix_proposal

                return self._review_cycle.raise_pr(incident, fix_proposal)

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
