import uuid
from datetime import UTC, datetime

from app.models.deployment import Deployment
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow


def _make_deployment(db_session) -> tuple[Incident, Deployment]:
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
        pipeline_stages=[{"name": "checkout", "label": "Checkout code", "status": "running"}],
    )
    db_session.add(deployment)
    db_session.commit()
    return incident, deployment


def test_list_deployments_reflects_persisted_state(client, db_session):
    incident, deployment = _make_deployment(db_session)

    response = client.get("/deployments")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == str(deployment.id)
    assert body[0]["incident_id"] == str(incident.id)
    assert body[0]["status"] == "running"
    assert body[0]["pipeline_stages"][0]["name"] == "checkout"


def test_get_deployment_detail(client, db_session):
    _incident, deployment = _make_deployment(db_session)

    response = client.get(f"/deployments/{deployment.id}")

    assert response.status_code == 200
    assert response.json()["source_commit"] == "fake-merge-000001"


def test_get_unknown_deployment_returns_404(client):
    response = client.get(f"/deployments/{uuid.uuid4()}")

    assert response.status_code == 404
