import networkx as nx
from app.agents.fixer import FixerOrchestrator
from app.agents.rca.context_agent import ContextAgent
from app.agents.rca.dependency_agent import DependencyAgent
from app.agents.rca.log_agent import LogAgent
from app.agents.reviewer import ReviewDecision, ReviewerAgent
from app.integrations.github_client import GitHubClient
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.orchestration import incident_workflow
from app.orchestration.incident_cycle import IncidentCycle
from app.orchestration.review_cycle import ReviewCycle
from app.sandbox.validator import SandboxValidator
from sqlalchemy import select

from tests.integration.fakes import (
    FakeGraphifyClient,
    FakeRepo,
    FakeSandboxFactory,
    FakeSignozClient,
    ScriptedReviewStrategy,
    ScriptedSandboxHandle,
)

PASSING_SANDBOX_RUN = [(0, "patch applied"), (0, "1 passed"), (0, "12 passed")]


def _build_cycle(db_session, sandbox_handles, review_decisions):
    graph = nx.DiGraph()
    graph.add_node("video-streaming-app-backend", kind="service")

    fixer = FixerOrchestrator(
        log_agent=LogAgent(FakeSignozClient(logs=[{"message": "500 from /upload"}])),
        context_agent=ContextAgent(FakeGraphifyClient(graph)),
        dependency_agent=DependencyAgent(FakeGraphifyClient(graph)),
        incident_history=IncidentHistoryRepository(db_session),
    )
    repo = FakeRepo()
    review_cycle = ReviewCycle(
        db_session,
        github_client=GitHubClient(),
        repo=repo,
        reviewer=ReviewerAgent(ScriptedReviewStrategy(review_decisions)),
        incident_history=IncidentHistoryRepository(db_session),
    )
    sandbox_factory = FakeSandboxFactory(sandbox_handles)
    cycle = IncidentCycle(
        db_session, fixer, SandboxValidator(), sandbox_factory, review_cycle=review_cycle
    )
    return cycle, sandbox_factory, repo


def _make_incident(db_session) -> Incident:
    incident = Incident(service="video-streaming-app-backend")
    incident_workflow.initialize(incident)
    db_session.add(incident)
    db_session.flush()
    return incident


def test_rejection_records_feedback_and_a_revised_attempt_is_generated(db_session):
    incident = _make_incident(db_session)
    rejection_rationale = "Diff touches an unrelated module — scope is too broad."

    handles = [
        ScriptedSandboxHandle(list(PASSING_SANDBOX_RUN)),
        ScriptedSandboxHandle(list(PASSING_SANDBOX_RUN)),
    ]
    decisions = [
        ReviewDecision(approved=False, rationale=rejection_rationale),
        ReviewDecision(approved=True, rationale="Looks good — scope matches the incident."),
    ]
    cycle, sandbox_factory, repo = _build_cycle(db_session, handles, decisions)

    result = cycle.run(incident)

    assert incident.attempt_count == 1
    assert incident.status == "deploying"
    assert result.review_decision == "approved"

    # Two PRs were raised — one per attempt.
    assert len(repo.created_pulls) == 2

    # The rejection notes must have reached the fixer for attempt 2 (FR-016).
    fix_proposals = db_session.scalars(
        select(FixProposal)
        .where(FixProposal.incident_id == incident.id)
        .order_by(FixProposal.attempt_number)
    ).all()
    assert len(fix_proposals) == 2
    assert fix_proposals[0].attempt_number == 1
    assert fix_proposals[1].attempt_number == 2
    assert rejection_rationale in fix_proposals[1].diff


def test_three_consecutive_rejections_escalate(db_session):
    incident = _make_incident(db_session)

    handles = [ScriptedSandboxHandle(list(PASSING_SANDBOX_RUN)) for _ in range(3)]
    decisions = [
        ReviewDecision(approved=False, rationale=f"rejected attempt {n}") for n in range(1, 4)
    ]
    cycle, sandbox_factory, repo = _build_cycle(db_session, handles, decisions)

    result = cycle.run(incident)

    assert incident.status == "escalated"
    assert incident.escalated_at is not None
    assert incident.attempt_count == 3
    assert result.review_decision == "rejected"
    assert len(repo.created_pulls) == 3
