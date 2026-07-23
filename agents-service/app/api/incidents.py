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


def _latest_pull_request(db: Session, incident_id: uuid.UUID) -> PullRequest | None:
    stmt = (
        select(PullRequest)
        .join(FixProposal, PullRequest.fix_proposal_id == FixProposal.id)
        .where(FixProposal.incident_id == incident_id)
        .order_by(PullRequest.created_at.desc())
    )
    return db.scalars(stmt).first()


def _serialize_summary(db: Session, incident: Incident) -> dict:
    pull_request = _latest_pull_request(db, incident.id)
    return {
        "id": str(incident.id),
        "status": incident.status,
        "service": incident.service,
        "root_cause_summary": incident.root_cause_summary,
        "attempt_count": incident.attempt_count,
        "pull_request_url": pull_request.github_pr_url if pull_request else None,
        "created_at": _isoformat(incident.created_at),
        "updated_at": _isoformat(incident.updated_at),
        "resolved_at": _isoformat(incident.resolved_at),
        "escalated_at": _isoformat(incident.escalated_at),
    }


@router.get("/incidents")
def list_incidents(db: Session = Depends(get_db)) -> list[dict]:
    """`GET /incidents` — newest first, mirroring `getAllUploads`
    (contracts/incidents-api.md). Every field traces back to persisted
    Incident state, never a fabricated value (Constitution Principle III)."""
    incidents = db.scalars(select(Incident).order_by(Incident.created_at.desc())).all()
    return [_serialize_summary(db, incident) for incident in incidents]


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    """`GET /incidents/:id` — full detail including the append-only
    `state_history` audit trail (FR-023) and linked Fix Proposals/Pull
    Request/Deployment (contracts/incidents-api.md)."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="incident not found")

    fix_proposals = db.scalars(
        select(FixProposal)
        .where(FixProposal.incident_id == incident.id)
        .order_by(FixProposal.attempt_number)
    ).all()

    pull_request = _latest_pull_request(db, incident.id)
    deployment = None
    if pull_request is not None:
        deployment = db.scalars(
            select(Deployment)
            .where(Deployment.pull_request_id == pull_request.id)
            .order_by(Deployment.started_at.desc())
        ).first()

    return {
        "id": str(incident.id),
        "status": incident.status,
        "service": incident.service,
        "root_cause_summary": incident.root_cause_summary,
        "evidence": incident.evidence,
        "attempt_count": incident.attempt_count,
        "state_history": [
            {"status": entry.status, "at": _isoformat(entry.at)}
            for entry in incident.state_transitions
        ],
        "fix_proposals": [
            {
                "attempt_number": fp.attempt_number,
                "diff": fp.diff,
                "validation_result": fp.validation_result,
                "validation_notes": fp.validation_notes,
            }
            for fp in fix_proposals
        ],
        "pull_request": (
            {
                "id": str(pull_request.id),
                "github_pr_url": pull_request.github_pr_url,
                "review_decision": pull_request.review_decision,
                "review_rationale": pull_request.review_rationale,
            }
            if pull_request
            else None
        ),
        "deployment": (
            {
                "id": str(deployment.id),
                "status": deployment.status,
                "failure_classification": deployment.failure_classification,
                "pipeline_stages": deployment.pipeline_stages or [],
            }
            if deployment
            else None
        ),
    }
