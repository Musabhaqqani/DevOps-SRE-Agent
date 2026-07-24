import networkx as nx
from app.agents.fixer import FixerOrchestrator
from app.agents.rca.context_agent import ContextAgent
from app.agents.rca.dependency_agent import DependencyAgent
from app.agents.rca.log_agent import LogAgent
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
    ScriptedSandboxHandle,
)

PASSING_SANDBOX_RUN = [(0, "patch applied"), (0, "1 passed"), (0, "12 passed")]


def _build_cycle(db_session, sandbox_handles):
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
        incident_history=IncidentHistoryRepository(db_session),
    )
    sandbox_factory = FakeSandboxFactory(sandbox_handles)
    cycle = IncidentCycle(
        db_session, fixer, SandboxValidator(), sandbox_factory, review_cycle=review_cycle
    )
    return cycle, sandbox_factory, repo, review_cycle


def _make_incident(db_session) -> Incident:
    incident = Incident(service="video-streaming-app-backend")
    incident_workflow.initialize(incident)
    db_session.add(incident)
    db_session.flush()
    return incident


def test_run_stops_at_pr_raised_waiting_for_a_human_decision(db_session):
    incident = _make_incident(db_session)
    handle = ScriptedSandboxHandle(list(PASSING_SANDBOX_RUN))
    cycle, _sandbox_factory, repo, _review_cycle = _build_cycle(db_session, [handle])

    pull_request = cycle.run(incident)

    assert incident.status == "pr_raised"
    assert pull_request.review_decision is None
    assert len(repo.created_pulls) == 1


def test_rejection_records_feedback_and_a_revised_attempt_is_generated(db_session):
    incident = _make_incident(db_session)
    rejection_rationale = "Diff touches an unrelated module — scope is too broad."

    handles = [
        ScriptedSandboxHandle(list(PASSING_SANDBOX_RUN)),
        ScriptedSandboxHandle(list(PASSING_SANDBOX_RUN)),
    ]
    cycle, sandbox_factory, repo, review_cycle = _build_cycle(db_session, handles)

    # A human reviews the first PR raised and rejects it (FR-016) — this is
    # what the "Reject" button in the review UI does.
    first_pr = cycle.run(incident)
    review_cycle.reject(incident, first_pr, rejection_rationale)
    assert incident.status == "reviewed"

    # ...which triggers a revised attempt, exactly like a sandbox-validation
    # failure would (the same shared 3-attempt cap, FR-013).
    second_pr = cycle.retry_after_rejection(incident, rejection_rationale)

    assert incident.attempt_count == 1
    assert incident.status == "pr_raised"
    assert second_pr.review_decision is None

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

    # A human can now approve the revised PR, completing the demo path.
    merge_sha = review_cycle.approve(incident, second_pr, "Looks good now.")
    assert incident.status == "reviewed"
    assert merge_sha is not None

    # ...and separately choose to trigger a build.
    review_cycle.start_build(incident)
    assert incident.status == "deploying"


def test_three_consecutive_rejections_escalate(db_session):
    incident = _make_incident(db_session)
    handles = [ScriptedSandboxHandle(list(PASSING_SANDBOX_RUN)) for _ in range(3)]
    cycle, sandbox_factory, repo, review_cycle = _build_cycle(db_session, handles)

    pull_request = cycle.run(incident)
    result = None
    for n in range(1, 4):
        review_cycle.reject(incident, pull_request, f"rejected attempt {n}")
        result = cycle.retry_after_rejection(incident, f"rejected attempt {n}")
        if result is None:
            break
        pull_request = result

    assert incident.status == "escalated"
    assert incident.escalated_at is not None
    assert incident.attempt_count == 3
    # The 3rd rejection exhausted the cap — retry_after_rejection returns
    # None rather than raising a 4th PR that could never be reviewed.
    assert result is None
    assert len(repo.created_pulls) == 3
