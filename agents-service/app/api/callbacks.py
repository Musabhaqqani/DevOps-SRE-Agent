import hmac
import logging
import os
import uuid
from datetime import UTC, datetime
from typing import Protocol

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.agents.watchdog import UnknownDeployStepError, classify_failure
from app.integrations.db import get_db
from app.models.deployment import Deployment
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow
from app.sandbox.provisioner import SandboxProvisioner

logger = logging.getLogger("agents_service.callbacks")
router = APIRouter()

REQUIRED_FAILED_FIELDS = ("deployment_id", "status")


def mark_pull_request_merged(pull_request: PullRequest, merged_at: datetime | None = None) -> None:
    """Sets `PullRequest.merged_at` on merge — idempotent (a no-op if already
    set). This is the incident-side prerequisite `POST
    /callbacks/deployment-result` (FR-019) depends on: by the time a
    deployment result comes back, the PR it deployed must already be marked
    merged. Called by the WatchDog agent's merge step (FR-018)."""
    if pull_request.merged_at is not None:
        return
    pull_request.merged_at = merged_at or datetime.now(UTC)


class SandboxReprovisioner(Protocol):
    """Provisions a fresh sandbox against a given commit (T070). A real
    implementation wraps `sandbox/provisioner.py`'s Docker-backed
    provisioner; tests substitute a fake so the callback route is testable
    without a Docker daemon (Constitution Principle II)."""

    def provision(self, source_commit: str) -> str: ...


class DockerSandboxReprovisioner:
    """Default `SandboxReprovisioner` — provisions a real sandbox container
    via the Docker SDK and returns its container ref."""

    def provision(self, source_commit: str) -> str:
        image = os.environ.get("SANDBOX_IMAGE", "video-streaming-app-sandbox:latest")
        container = SandboxProvisioner().provision(image, source_commit)
        return container.id


def get_sandbox_reprovisioner() -> SandboxReprovisioner:
    return DockerSandboxReprovisioner()


def _verify_bearer_token(header_value: str | None) -> bool:
    if not header_value or not header_value.startswith("Bearer "):
        return False
    provided = header_value.removeprefix("Bearer ").strip()
    expected = os.environ["WATCHDOG_CALLBACK_TOKEN"]
    return hmac.compare_digest(provided, expected)


def _incident_for_deployment(db: Session, deployment: Deployment) -> Incident | None:
    pull_request = db.get(PullRequest, deployment.pull_request_id)
    if pull_request is None:
        return None
    fix_proposal = db.get(FixProposal, pull_request.fix_proposal_id)
    if fix_proposal is None:
        return None
    return db.get(Incident, fix_proposal.incident_id)


def _reprovision_sandbox(
    db: Session, incident: Incident, deployment: Deployment, reprovisioner: SandboxReprovisioner
) -> Sandbox:
    """Provisions a fresh Sandbox against the currently-deployed failing
    commit when a code-caused deployment failure reopens an incident into
    `analyzing` (FR-020, contracts/watchdog-callback.md) — the next RCA cycle
    validates its fix attempt against this sandbox, same as the initial
    cycle (T036)."""
    source_commit = deployment.source_commit or "HEAD"
    container_ref = reprovisioner.provision(source_commit)
    sandbox = Sandbox(
        incident_id=incident.id,
        container_ref=container_ref,
        source_commit=source_commit,
        status="ready",
    )
    db.add(sandbox)
    db.flush()
    return sandbox


@router.post("/callbacks/deployment-result")
async def deployment_result(
    request: Request,
    db: Session = Depends(get_db),
    reprovisioner: SandboxReprovisioner = Depends(get_sandbox_reprovisioner),
):
    """Implements contracts/watchdog-callback.md (FR-018-FR-021). Called by
    `deploy-dev.yml` at the end of a WatchDog-triggered deployment run."""
    if not _verify_bearer_token(request.headers.get("Authorization")):
        logger.warning("Rejected deployment-result callback: invalid bearer token")
        return JSONResponse(status_code=401, content={"error": "invalid token"})

    payload = await request.json()

    missing = [field for field in REQUIRED_FAILED_FIELDS if not payload.get(field)]
    if missing:
        return JSONResponse(
            status_code=400, content={"error": f"missing required field(s): {', '.join(missing)}"}
        )

    status = payload["status"]
    if status not in ("succeeded", "failed"):
        return JSONResponse(
            status_code=400, content={"error": "status must be 'succeeded' or 'failed'"}
        )

    failed_step = payload.get("failed_step")
    if status == "failed" and not failed_step:
        return JSONResponse(
            status_code=400, content={"error": "failed_step is required when status='failed'"}
        )

    try:
        deployment_id = uuid.UUID(str(payload["deployment_id"]))
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "unknown deployment_id"})

    deployment = db.get(Deployment, deployment_id)
    incident = _incident_for_deployment(db, deployment) if deployment else None
    if deployment is None or incident is None:
        logger.warning("Deployment-result callback for unknown deployment_id %s", deployment_id)
        return JSONResponse(status_code=400, content={"error": "unknown deployment_id"})

    logger.info(
        "Deployment-result callback: deployment=%s incident=%s status=%s failed_step=%s",
        deployment.id,
        incident.id,
        status,
        failed_step,
    )

    deployment.completed_at = datetime.now(UTC)
    if payload.get("github_actions_run_id"):
        deployment.github_actions_run_id = str(payload["github_actions_run_id"])

    if status == "succeeded":
        deployment.status = "succeeded"
        incident_workflow.transition(incident, "resolved")
        db.commit()
        logger.info("Incident %s resolved by deployment %s", incident.id, deployment.id)
        return {"incident_status": "resolved"}

    try:
        classification = classify_failure(failed_step)
    except UnknownDeployStepError:
        logger.warning("Unrecognized failed_step %r for deployment %s", failed_step, deployment.id)
        return JSONResponse(
            status_code=400, content={"error": f"unrecognized failed_step: {failed_step!r}"}
        )

    deployment.status = "failed"
    deployment.failure_classification = classification

    if classification == "code_caused":
        incident_workflow.transition(incident, "analyzing")
        _reprovision_sandbox(db, incident, deployment, reprovisioner)
        new_status = "analyzing"
    else:
        incident_workflow.transition(incident, "fix_proposed")
        new_status = "fix_proposed"

    db.commit()
    logger.info(
        "Deployment %s failed (%s) — incident %s reopened at %s",
        deployment.id,
        classification,
        incident.id,
        new_status,
    )
    return {"incident_status": new_status, "failure_classification": classification}
