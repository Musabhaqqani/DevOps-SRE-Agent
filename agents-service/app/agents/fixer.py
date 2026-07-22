import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from app.agents.rca.context_agent import ContextAgent
from app.agents.rca.dependency_agent import DependencyAgent
from app.agents.rca.log_agent import LogAgent
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident

EVIDENCE_WINDOW = timedelta(hours=1)


class FixGenerator(Protocol):
    """Produces a concrete diff from RCA evidence (FR-009). The real
    implementation is an LLM call; kept pluggable so this module's actual
    responsibility — orchestration, evidence-gathering, and the
    revise-on-failure retry loop — is testable deterministically without one
    (Constitution Principle II)."""

    def propose_fix(
        self, incident: Incident, evidence: dict[str, Any], previous_attempt_notes: str | None
    ) -> str: ...


class HeuristicFixGenerator:
    """Placeholder `FixGenerator` used until a real LLM-backed implementation
    is wired in — no LLM provider is a dependency of this service yet. Keeps
    the orchestration/retry pipeline around it fully exercisable end-to-end
    ahead of that integration landing."""

    def propose_fix(
        self, incident: Incident, evidence: dict[str, Any], previous_attempt_notes: str | None
    ) -> str:
        revision_note = (
            f" — revised after: {previous_attempt_notes}" if previous_attempt_notes else ""
        )
        return f"# fix proposal for {incident.service}{revision_note}\n"


@dataclass
class RootCauseAnalysis:
    summary: str
    evidence: dict[str, Any]


class FixerOrchestrator:
    """RCA+Fixer orchestrator (FR-008, FR-009, FR-012): combines Log/Context/
    Dependency Agent output + incident history into a root cause hypothesis,
    produces a Fix Proposal diff, and on sandbox-validation or reviewer
    failure resubmits a revised fix using the failure detail."""

    def __init__(
        self,
        log_agent: LogAgent,
        context_agent: ContextAgent,
        dependency_agent: DependencyAgent,
        incident_history: IncidentHistoryRepository,
        fix_generator: FixGenerator | None = None,
    ) -> None:
        self._log_agent = log_agent
        self._context_agent = context_agent
        self._dependency_agent = dependency_agent
        self._incident_history = incident_history
        self._fix_generator = fix_generator or HeuristicFixGenerator()

    def analyze(self, incident: Incident, now: datetime | None = None) -> RootCauseAnalysis:
        until = now or datetime.now(UTC)
        since = until - EVIDENCE_WINDOW

        logs = self._log_agent.gather_evidence(incident.service, since, until)
        context = self._context_agent.gather_context(incident.service)
        dependencies = self._dependency_agent.gather_dependencies(incident.service)
        history = self._incident_history.similar_incidents(incident.service)

        evidence = {
            "logs": logs,
            "context": context,
            "dependencies": dependencies,
            "similar_incidents": [entry.summary for entry in history],
        }
        return RootCauseAnalysis(summary=self._summarize(incident, evidence), evidence=evidence)

    def _summarize(self, incident: Incident, evidence: dict[str, Any]) -> str:
        dependency_count = len(evidence["dependencies"].get("upstream", [])) + len(
            evidence["dependencies"].get("downstream", [])
        )
        return (
            f"{incident.service}: {len(evidence['logs'])} log signal(s) gathered, "
            f"{len(evidence['context'].get('matched_nodes', []))} related code node(s), "
            f"{dependency_count} dependency edge(s) inspected, "
            f"{len(evidence['similar_incidents'])} similar prior incident(s) considered."
        )

    def propose_fix(
        self,
        incident: Incident,
        analysis: RootCauseAnalysis,
        sandbox_id: uuid.UUID,
        attempt_number: int,
        previous_attempt_notes: str | None = None,
    ) -> FixProposal:
        diff = self._fix_generator.propose_fix(incident, analysis.evidence, previous_attempt_notes)
        return FixProposal(
            incident_id=incident.id,
            attempt_number=attempt_number,
            diff=diff,
            sandbox_id=sandbox_id,
            validation_result="pending",
        )
