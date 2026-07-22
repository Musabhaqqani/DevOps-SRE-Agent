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

    fixer = FixerOrchestrator(
        log_agent=LogAgent(FakeSignozClient(logs=[{"message": "500 from /upload"}])),
        context_agent=ContextAgent(FakeGraphifyClient(graph)),
        dependency_agent=DependencyAgent(FakeGraphifyClient(graph)),
        incident_history=IncidentHistoryRepository(db_session),
    )
    validator = SandboxValidator(test_command="npm test")
    sandbox_factory = FakeSandboxFactory(handles)
    return IncidentCycle(db_session, fixer, validator, sandbox_factory), sandbox_factory


def _make_incident(db_session) -> Incident:
    incident = Incident(service="video-streaming-app-backend")
    incident_workflow.initialize(incident)
    db_session.add(incident)
    db_session.flush()
    return incident


def _failing_repro_handle(notes: str) -> ScriptedSandboxHandle:
    return ScriptedSandboxHandle([(0, "patch applied"), (1, notes)])


def test_sandbox_failure_triggers_a_revised_attempt(db_session):
    incident = _make_incident(db_session)

    handles = [
        _failing_repro_handle("still 500s on /upload"),
        ScriptedSandboxHandle([(0, "patch applied"), (0, "1 passed"), (0, "12 passed")]),
    ]
    cycle, sandbox_factory = _build_cycle(db_session, handles)

    fix_proposal = cycle.run(incident)

    assert incident.status == "validating"
    assert incident.attempt_count == 1
    assert fix_proposal.validation_result == "passed"
    assert fix_proposal.attempt_number == 2
    assert len(sandbox_factory.provisioned) == 2
    assert len(sandbox_factory.torn_down) == 2

    # The revised attempt's diff request must have carried the prior
    # failure's detail forward (FR-012) — the heuristic fix generator embeds
    # it verbatim so this is directly observable on the diff.
    assert "still 500s on /upload" in fix_proposal.diff


def test_three_consecutive_failures_escalate(db_session):
    incident = _make_incident(db_session)

    handles = [_failing_repro_handle(f"attempt {n} still fails") for n in range(1, 4)]
    cycle, sandbox_factory = _build_cycle(db_session, handles)

    fix_proposal = cycle.run(incident)

    assert incident.status == "escalated"
    assert incident.escalated_at is not None
    assert incident.attempt_count == 3
    assert fix_proposal.attempt_number == 3
    assert fix_proposal.validation_result == "failed_repro"
    assert len(sandbox_factory.provisioned) == 3

    statuses = [entry.status for entry in incident.state_transitions]
    assert statuses == [
        "received",
        "analyzing",
        "fix_proposed",
        "validating",
        "fix_proposed",
        "validating",
        "fix_proposed",
        "validating",
        "escalated",
    ]
