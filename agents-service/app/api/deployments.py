import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.db import get_db
from app.models.deployment import Deployment
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest

router = APIRouter()


def _isoformat(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _deployment_context(db: Session, deployment: Deployment) -> tuple[PullRequest, Incident]:
    pull_request = db.get(PullRequest, deployment.pull_request_id)
    fix_proposal = db.get(FixProposal, pull_request.fix_proposal_id)
    incident = db.get(Incident, fix_proposal.incident_id)
    return pull_request, incident


def _serialize(deployment: Deployment, pull_request: PullRequest, incident: Incident) -> dict:
    return {
        "id": str(deployment.id),
        "incident_id": str(incident.id),
        "service": incident.service,
        "pull_request_url": pull_request.github_pr_url,
        "status": deployment.status,
        "failure_classification": deployment.failure_classification,
        "pipeline_stages": deployment.pipeline_stages or [],
        "source_commit": deployment.source_commit,
        "started_at": _isoformat(deployment.started_at),
        "completed_at": _isoformat(deployment.completed_at),
    }


@router.get("/deployments")
def list_deployments(db: Session = Depends(get_db)) -> list[dict]:
    """`GET /deployments` — every deployment run, newest first. Backs the
    "Pipeline" tab's CloudBees/Jenkins-style build list."""
    deployments = db.scalars(select(Deployment).order_by(Deployment.started_at.desc())).all()
    result = []
    for deployment in deployments:
        pull_request, incident = _deployment_context(db, deployment)
        result.append(_serialize(deployment, pull_request, incident))
    return result


@router.get("/deployments/{deployment_id}")
def get_deployment(deployment_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    deployment = db.get(Deployment, deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    pull_request, incident = _deployment_context(db, deployment)
    return _serialize(deployment, pull_request, incident)
