import networkx as nx
from app.agents.fixer import FixerOrchestrator
from app.agents.rca.context_agent import ContextAgent
from app.agents.rca.dependency_agent import DependencyAgent
from app.agents.rca.log_agent import LogAgent
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.incident import Incident
from app.orchestration import incident_workflow
from app.orchestration.incident_cycle import IncidentCycle
from app.sandbox.validator import SandboxValidator

from tests.integration.fakes import (
    FakeGraphifyClient,
    FakeSandboxFactory,
    FakeSignozClient,
    ScriptedSandboxHandle,
)


def _build_cycle(db_session, handles):
    graph = nx.DiGraph()
    graph.add_node("video-streaming-app-backend", kind="service")
    graph.add_node("upload-worker", kind="service")
    graph.add_edge("upload-worker", "video-streaming-app-backend")

    fixer = FixerOrchestrator(
        log_agent=LogAgent(FakeSignozClient(logs=[{"message": "500 from /upload"}])),
        context_agent=ContextAgent(FakeGraphifyClient(graph)),
        dependency_agent=DependencyAgent(FakeGraphifyClient(graph)),
        incident_history=IncidentHistoryRepository(db_session),
    )
    validator = SandboxValidator(test_command="npm test")
    sandbox_factory = FakeSandboxFactory(handles)
    return IncidentCycle(db_session, fixer, validator, sandbox_factory), sandbox_factory


def _make_incident(db_session, service: str = "video-streaming-app-backend") -> Incident:
    incident = Incident(service=service)
    incident_workflow.initialize(incident)
    db_session.add(incident)
    db_session.flush()
    return incident


def test_full_incident_cycle_reaches_validating_passed_in_one_attempt(db_session):
    incident = _make_incident(db_session)

    handle = ScriptedSandboxHandle(
        [
            (0, "patch applied"),
            (0, "1 passed"),  # repro command no longer fails
            (0, "12 passed"),  # full suite green
        ]
    )
    cycle, sandbox_factory = _build_cycle(db_session, [handle])

    fix_proposal = cycle.run(incident)

    assert incident.status == "validating"
    assert incident.attempt_count == 0
    assert incident.root_cause_summary is not None
    # The raw evidence root_cause_summary was derived from must be persisted
    # too, not just the aggregate sentence (so the UI can show the actual
    # error, not only a summary of it).
    assert incident.evidence["logs"] == [{"message": "500 from /upload"}]
    assert fix_proposal.validation_result == "passed"
    assert fix_proposal.attempt_number == 1
    assert len(sandbox_factory.torn_down) == 1

    statuses = [entry.status for entry in incident.state_transitions]
    assert statuses == ["received", "analyzing", "fix_proposed", "validating"]
