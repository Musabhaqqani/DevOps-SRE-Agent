from datetime import UTC, datetime

from app.agents.devops_pipeline import PIPELINE_STAGES, DevOpsPipelineSimulator
from app.models.deployment import Deployment
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow


def _make_deploying_incident(db_session) -> tuple[Incident, Deployment]:
    incident = Incident(service="video-streaming-app-backend")
    incident_workflow.initialize(incident)
    for target in ("analyzing", "fix_proposed", "validating", "pr_raised", "reviewed", "deploying"):
        incident_workflow.transition(incident, target)
    db_session.add(incident)
    db_session.flush()

    sandbox = Sandbox(
        incident_id=incident.id, container_ref="fake", source_commit="deadbeef", status="ready"
    )
    db_session.add(sandbox)
    db_session.flush()

    fix_proposal = FixProposal(
        incident_id=incident.id,
        attempt_number=1,
        diff="--- a/x\n+++ b/x\n",
        sandbox_id=sandbox.id,
        validation_result="passed",
    )
    db_session.add(fix_proposal)
    db_session.flush()

    pull_request = PullRequest(
        fix_proposal_id=fix_proposal.id,
        github_pr_number=1,
        github_pr_url="local-fake-github://pulls/1",
        review_decision="approved",
        merged_at=datetime.now(UTC),
    )
    db_session.add(pull_request)
    db_session.flush()

    deployment = Deployment(
        pull_request_id=pull_request.id,
        github_actions_run_id="",
        status="running",
        source_commit="fake-merge-000001",
    )
    db_session.add(deployment)
    db_session.commit()
    return incident, deployment


async def test_pipeline_progresses_every_stage_and_resolves_the_incident(db_session):
    incident, deployment = _make_deploying_incident(db_session)
    simulator = DevOpsPipelineSimulator(db_session, stage_seconds=0.01)

    await simulator.run(incident, deployment)

    assert deployment.status == "succeeded"
    assert deployment.completed_at is not None
    assert incident.status == "resolved"
    assert incident.resolved_at is not None

    stages = deployment.pipeline_stages
    assert [s["name"] for s in stages] == [name for name, _label in PIPELINE_STAGES]
    assert all(stage["status"] == "succeeded" for stage in stages)
    assert all(stage["started_at"] and stage["completed_at"] for stage in stages)

    # Reading the in-memory attribute isn't enough: it stays correct even
    # if the assignments inside run() never actually got flushed to the
    # DB (e.g. because the dicts were mutated in place, so SQLAlchemy's
    # change-detection saw no difference from the last-committed value and
    # silently skipped the column in the UPDATE). Force a real round trip.
    db_session.expire_all()
    persisted = db_session.get(Deployment, deployment.id)
    persisted_stages = persisted.pipeline_stages
    assert all(stage["status"] == "succeeded" for stage in persisted_stages)
    assert all(stage["started_at"] and stage["completed_at"] for stage in persisted_stages)


async def test_state_history_shows_deploying_to_resolved(db_session):
    incident, deployment = _make_deploying_incident(db_session)
    simulator = DevOpsPipelineSimulator(db_session, stage_seconds=0.01)

    await simulator.run(incident, deployment)

    statuses = [entry.status for entry in incident.state_transitions]
    assert statuses[-1] == "resolved"
