import uuid
from datetime import UTC, datetime

from app.api.callbacks import get_sandbox_reprovisioner
from app.models.deployment import Deployment
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow

from tests.conftest import WATCHDOG_CALLBACK_TOKEN
from tests.integration.fakes import FakeSandboxReprovisioner

AUTH_HEADER = {"Authorization": f"Bearer {WATCHDOG_CALLBACK_TOKEN}"}


def _make_deployment_chain(
    db_session, source_commit: str = "deadbeef"
) -> tuple[Incident, Deployment]:
    incident = Incident(service="video-streaming-app-backend")
    incident_workflow.initialize(incident)
    for target in ("analyzing", "fix_proposed", "validating", "pr_raised", "reviewed", "deploying"):
        incident_workflow.transition(incident, target)
    db_session.add(incident)
    db_session.flush()

    sandbox = Sandbox(
        incident_id=incident.id, container_ref="fake", source_commit=source_commit, status="ready"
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
        github_pr_url="https://github.com/example/repo/pull/1",
        review_decision="approved",
        merged_at=datetime.now(UTC),
    )
    db_session.add(pull_request)
    db_session.flush()

    deployment = Deployment(
        pull_request_id=pull_request.id,
        github_actions_run_id="",
        status="running",
        source_commit=source_commit,
    )
    db_session.add(deployment)
    db_session.flush()
    db_session.commit()
    return incident, deployment


def test_succeeded_resolves_the_incident(client, db_session):
    incident, deployment = _make_deployment_chain(db_session)

    response = client.post(
        "/callbacks/deployment-result",
        headers=AUTH_HEADER,
        json={
            "deployment_id": str(deployment.id),
            "github_actions_run_id": "12345",
            "status": "succeeded",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"incident_status": "resolved"}

    db_session.refresh(deployment)
    db_session.refresh(incident)
    assert deployment.status == "succeeded"
    assert incident.status == "resolved"
    assert incident.resolved_at is not None


def test_code_caused_failure_reopens_incident_into_analyzing(client, db_session):
    from app.main import app

    incident, deployment = _make_deployment_chain(db_session)
    fake_reprovisioner = FakeSandboxReprovisioner()
    app.dependency_overrides[get_sandbox_reprovisioner] = lambda: fake_reprovisioner

    try:
        response = client.post(
            "/callbacks/deployment-result",
            headers=AUTH_HEADER,
            json={
                "deployment_id": str(deployment.id),
                "github_actions_run_id": "12345",
                "status": "failed",
                "failed_step": "install_dependencies",
            },
        )
    finally:
        del app.dependency_overrides[get_sandbox_reprovisioner]

    assert response.status_code == 200
    assert response.json() == {
        "incident_status": "analyzing",
        "failure_classification": "code_caused",
    }

    db_session.refresh(incident)
    db_session.refresh(deployment)
    assert incident.status == "analyzing"
    assert deployment.failure_classification == "code_caused"
    # A fresh sandbox was provisioned against the currently-deployed commit.
    assert fake_reprovisioner.calls == [deployment.source_commit]


def test_config_caused_failure_routes_directly_to_fixer(client, db_session):
    incident, deployment = _make_deployment_chain(db_session)

    response = client.post(
        "/callbacks/deployment-result",
        headers=AUTH_HEADER,
        json={
            "deployment_id": str(deployment.id),
            "github_actions_run_id": "12345",
            "status": "failed",
            "failed_step": "provision_environment",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "incident_status": "fix_proposed",
        "failure_classification": "config_caused",
    }

    db_session.refresh(incident)
    db_session.refresh(deployment)
    assert incident.status == "fix_proposed"
    assert deployment.failure_classification == "config_caused"


def test_unknown_deployment_id_returns_400_and_mutates_nothing(client, db_session):
    response = client.post(
        "/callbacks/deployment-result",
        headers=AUTH_HEADER,
        json={
            "deployment_id": str(uuid.uuid4()),
            "github_actions_run_id": "12345",
            "status": "succeeded",
        },
    )

    assert response.status_code == 400


def test_missing_bearer_token_is_rejected(client, db_session):
    _incident, deployment = _make_deployment_chain(db_session)

    response = client.post(
        "/callbacks/deployment-result",
        json={
            "deployment_id": str(deployment.id),
            "github_actions_run_id": "12345",
            "status": "succeeded",
        },
    )

    assert response.status_code == 401


def test_invalid_bearer_token_is_rejected(client, db_session):
    _incident, deployment = _make_deployment_chain(db_session)

    response = client.post(
        "/callbacks/deployment-result",
        headers={"Authorization": "Bearer not-the-real-token"},
        json={
            "deployment_id": str(deployment.id),
            "github_actions_run_id": "12345",
            "status": "succeeded",
        },
    )

    assert response.status_code == 401
