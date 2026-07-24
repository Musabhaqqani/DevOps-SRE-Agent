import uuid

from app.models.deployment import Deployment
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow


def _make_pr_raised_incident(db_session) -> tuple[Incident, PullRequest]:
    incident = Incident(service="video-streaming-app-backend")
    incident_workflow.initialize(incident)
    for target in ("analyzing", "fix_proposed", "validating", "pr_raised"):
        incident_workflow.transition(incident, target)
    incident.root_cause_summary = "video-streaming-app-backend: 2 log signal(s) gathered."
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
        diff="--- a/routes/uploadRoute.js\n+++ b/routes/uploadRoute.js\n",
        sandbox_id=sandbox.id,
        validation_result="passed",
    )
    db_session.add(fix_proposal)
    db_session.flush()

    pull_request = PullRequest(
        fix_proposal_id=fix_proposal.id,
        github_pr_number=101,
        github_pr_url="github://pulls/101",
    )
    db_session.add(pull_request)
    db_session.flush()
    db_session.commit()
    return incident, pull_request


def _fix_proposal_diff(db_session, pull_request) -> str:
    fix_proposal = db_session.get(FixProposal, pull_request.fix_proposal_id)
    return fix_proposal.diff


def test_list_pull_requests_reflects_persisted_state(client, db_session):
    incident, pull_request = _make_pr_raised_incident(db_session)

    response = client.get("/pull-requests")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == str(pull_request.id)
    assert body[0]["incident_id"] == str(incident.id)
    assert body[0]["review_decision"] is None
    assert body[0]["diff"] == _fix_proposal_diff(db_session, pull_request)
    # Never a real GitHub URL — this is the mocked review UI, and the UI must
    # be able to tell the difference to show its "hackathon mock" banner.
    assert body[0]["is_mocked"] is True


def test_get_pull_request_detail(client, db_session):
    _incident, pull_request = _make_pr_raised_incident(db_session)

    response = client.get(f"/pull-requests/{pull_request.id}")

    assert response.status_code == 200
    assert response.json()["root_cause_summary"].startswith("video-streaming-app-backend")


def test_get_unknown_pull_request_returns_404(client):
    response = client.get(f"/pull-requests/{uuid.uuid4()}")

    assert response.status_code == 404


def test_approve_merges_but_does_not_deploy(client, db_session):
    incident, pull_request = _make_pr_raised_incident(db_session)

    response = client.post(
        f"/pull-requests/{pull_request.id}/approve", json={"rationale": "Ship it."}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "approved"
    assert body["incident_status"] == "reviewed"
    assert "deployment_id" not in body

    db_session.refresh(incident)
    db_session.refresh(pull_request)
    assert incident.status == "reviewed"
    assert pull_request.review_decision == "approved"
    assert pull_request.review_rationale == "Ship it."
    assert pull_request.merged_at is not None

    assert db_session.query(Deployment).count() == 0


def test_trigger_build_creates_a_deployment_and_starts_deploying(client, db_session):
    incident, pull_request = _make_pr_raised_incident(db_session)
    client.post(f"/pull-requests/{pull_request.id}/approve", json={})

    response = client.post(f"/pull-requests/{pull_request.id}/trigger-build")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "build_triggered"
    assert body["incident_status"] == "deploying"
    assert body["deployment_id"]

    db_session.refresh(incident)
    assert incident.status == "deploying"

    deployment = db_session.get(Deployment, uuid.UUID(body["deployment_id"]))
    assert deployment is not None
    assert deployment.status == "running"
    assert deployment.pull_request_id == pull_request.id


def test_trigger_build_before_approval_returns_400(client, db_session):
    _incident, pull_request = _make_pr_raised_incident(db_session)

    response = client.post(f"/pull-requests/{pull_request.id}/trigger-build")

    assert response.status_code == 400


def test_trigger_build_twice_returns_400_the_second_time(client, db_session):
    _incident, pull_request = _make_pr_raised_incident(db_session)
    client.post(f"/pull-requests/{pull_request.id}/approve", json={})
    first = client.post(f"/pull-requests/{pull_request.id}/trigger-build")
    assert first.status_code == 200

    second = client.post(f"/pull-requests/{pull_request.id}/trigger-build")

    assert second.status_code == 400


def test_trigger_build_unknown_pull_request_returns_404(client):
    response = client.post(f"/pull-requests/{uuid.uuid4()}/trigger-build")

    assert response.status_code == 404


def test_reject_requires_feedback_notes(client, db_session):
    _incident, pull_request = _make_pr_raised_incident(db_session)

    response = client.post(f"/pull-requests/{pull_request.id}/reject", json={})

    assert response.status_code == 400


def test_reject_records_decision_and_leaves_incident_at_reviewed(client, db_session):
    incident, pull_request = _make_pr_raised_incident(db_session)

    response = client.post(
        f"/pull-requests/{pull_request.id}/reject",
        json={"feedback_notes": "Scope is too broad."},
    )

    assert response.status_code == 200
    assert response.json()["incident_status"] == "reviewed"

    db_session.refresh(incident)
    db_session.refresh(pull_request)
    assert incident.status == "reviewed"
    assert pull_request.review_decision == "rejected"
    assert pull_request.feedback_notes == "Scope is too broad."


def test_approve_unknown_pull_request_returns_404(client):
    response = client.post(f"/pull-requests/{uuid.uuid4()}/approve", json={})

    assert response.status_code == 404


def test_approve_when_incident_not_awaiting_review_returns_400(client, db_session):
    incident, pull_request = _make_pr_raised_incident(db_session)
    incident_workflow.transition(incident, "reviewed")
    db_session.commit()

    response = client.post(f"/pull-requests/{pull_request.id}/approve", json={})

    assert response.status_code == 400
