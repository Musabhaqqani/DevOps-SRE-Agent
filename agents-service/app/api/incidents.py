import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.db import get_db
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


def _latest_pull_requests_by_incident(
    db: Session, incident_ids: list[uuid.UUID]
) -> dict[uuid.UUID, PullRequest]:
    """Batched counterpart to `_latest_pull_request` for list views — one
    query for every incident's latest PR instead of one query per incident
    (each round-trip to the remote Neon instance costs real latency, so an
    N-incident list view was paying N sequential round-trips just for this)."""
    if not incident_ids:
        return {}
    stmt = (
        select(PullRequest, FixProposal.incident_id)
        .join(FixProposal, PullRequest.fix_proposal_id == FixProposal.id)
        .where(FixProposal.incident_id.in_(incident_ids))
        .order_by(PullRequest.created_at.desc())
    )
    latest: dict[uuid.UUID, PullRequest] = {}
    for pull_request, incident_id in db.execute(stmt).all():
        latest.setdefault(incident_id, pull_request)  # first row per id wins (desc order)
    return latest


def _serialize_summary(incident: Incident, pull_request: PullRequest | None) -> dict:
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
    latest_prs = _latest_pull_requests_by_incident(db, [incident.id for incident in incidents])
    return [_serialize_summary(incident, latest_prs.get(incident.id)) for incident in incidents]


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    """`GET /incidents/:id` — full detail including the append-only
    `state_history` audit trail (FR-023) and linked Fix Proposals/Pull
    Request (contracts/incidents-api.md)."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="incident not found")

    fix_proposals = db.scalars(
        select(FixProposal)
        .where(FixProposal.incident_id == incident.id)
        .order_by(FixProposal.attempt_number)
    ).all()

    pull_request = _latest_pull_request(db, incident.id)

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
    }
