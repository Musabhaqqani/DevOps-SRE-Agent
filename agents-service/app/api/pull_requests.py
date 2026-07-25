import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.db import get_db
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.orchestration.event_bus import EventBus
from app.orchestration.repo_factory import build_review_cycle

logger = logging.getLogger("agents_service.pull_requests")
router = APIRouter()


def _isoformat(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _pr_context(db: Session, pull_request: PullRequest) -> tuple[FixProposal, Incident]:
    fix_proposal = db.get(FixProposal, pull_request.fix_proposal_id)
    incident = db.get(Incident, fix_proposal.incident_id)
    return fix_proposal, incident


def _pr_contexts_batch(
    db: Session, pull_requests: list[PullRequest]
) -> dict[uuid.UUID, tuple[FixProposal, Incident]]:
    """Batched counterpart to `_pr_context` for list views — 2 queries total
    for the whole page instead of 2 queries per PR (each is a separate
    round-trip to the remote Neon instance)."""
    if not pull_requests:
        return {}
    fix_proposal_ids = [pr.fix_proposal_id for pr in pull_requests]
    fix_proposals = {
        fp.id: fp
        for fp in db.scalars(select(FixProposal).where(FixProposal.id.in_(fix_proposal_ids)))
    }
    incident_ids = [fp.incident_id for fp in fix_proposals.values()]
    incidents = {
        incident.id: incident
        for incident in db.scalars(select(Incident).where(Incident.id.in_(incident_ids)))
    }
    return {
        pr.id: (fix_proposals[pr.fix_proposal_id], incidents[fix_proposals[pr.fix_proposal_id].incident_id])
        for pr in pull_requests
    }


def _serialize(pull_request: PullRequest, fix_proposal: FixProposal, incident: Incident) -> dict:
    return {
        "id": str(pull_request.id),
        "incident_id": str(incident.id),
        "service": incident.service,
        "root_cause_summary": incident.root_cause_summary,
        "attempt_number": fix_proposal.attempt_number,
        "diff": fix_proposal.diff,
        "github_pr_number": pull_request.github_pr_number,
        "github_pr_url": pull_request.github_pr_url,
        "review_decision": pull_request.review_decision,
        "review_rationale": pull_request.review_rationale,
        "feedback_notes": pull_request.feedback_notes,
        "merged_at": _isoformat(pull_request.merged_at),
        "created_at": _isoformat(pull_request.created_at),
        "incident_status": incident.status,
        # For the demo/hackathon "mocked GitHub" review UI — nothing here
        # ever talks to real GitHub (scripts/local_fake_repo.py).
        "is_mocked": not pull_request.github_pr_url.startswith("https://github.com/"),
    }


@router.get("/pull-requests")
def list_pull_requests(db: Session = Depends(get_db)) -> list[dict]:
    """`GET /pull-requests` — every PR raised so far, newest first. Backs the
    review UI's list view (item 3/5: a mocked GitHub-style PR list, not a
    real GitHub integration)."""
    pull_requests = db.scalars(select(PullRequest).order_by(PullRequest.created_at.desc())).all()
    contexts = _pr_contexts_batch(db, pull_requests)
    return [
        _serialize(pull_request, *contexts[pull_request.id]) for pull_request in pull_requests
    ]


@router.get("/pull-requests/{pull_request_id}")
def get_pull_request(pull_request_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    pull_request = db.get(PullRequest, pull_request_id)
    if pull_request is None:
        raise HTTPException(status_code=404, detail="pull request not found")
    fix_proposal, incident = _pr_context(db, pull_request)
    return _serialize(pull_request, fix_proposal, incident)


@router.post("/pull-requests/{pull_request_id}/approve")
async def approve_pull_request(
    pull_request_id: uuid.UUID, request: Request, db: Session = Depends(get_db)
) -> dict:
    """A human clicking "Merge pull request" in the review UI. Synchronously
    merges the (mocked) PR, writes the Knowledge Base entry, and resolves
    the incident — fast, no sleeps. Merging is the last step in the flow
    now; nothing further happens automatically after it."""
    pull_request = db.get(PullRequest, pull_request_id)
    if pull_request is None:
        raise HTTPException(status_code=404, detail="pull request not found")

    fix_proposal, incident = _pr_context(db, pull_request)
    if incident.status != "pr_raised":
        return JSONResponse(
            status_code=400,
            content={"error": f"incident is at '{incident.status}', not awaiting review"},
        )

    body = await request.json() if await request.body() else {}
    rationale = (body or {}).get("rationale")

    review_cycle = build_review_cycle(db)
    if review_cycle is None:
        return JSONResponse(status_code=503, content={"error": "PR/review step is not configured"})

    review_cycle.approve(incident, pull_request, rationale)
    db.commit()
    logger.info("PR %s approved for incident %s", pull_request.id, incident.id)

    return {"status": "approved", "incident_status": incident.status}


@router.post("/pull-requests/{pull_request_id}/reject")
async def reject_pull_request(
    pull_request_id: uuid.UUID, request: Request, db: Session = Depends(get_db)
) -> dict:
    """A human clicking "Request changes" in the review UI. Records the
    decision synchronously; the actual revised-fix attempt (FR-016) is run
    asynchronously by the worker off the `pr_rejected` event, since it needs
    a fresh sandbox and an LLM call — real work, not a fast DB write."""
    pull_request = db.get(PullRequest, pull_request_id)
    if pull_request is None:
        raise HTTPException(status_code=404, detail="pull request not found")

    body = await request.json() if await request.body() else {}
    feedback_notes = (body or {}).get("feedback_notes")
    if not feedback_notes:
        return JSONResponse(status_code=400, content={"error": "feedback_notes is required"})

    fix_proposal, incident = _pr_context(db, pull_request)
    if incident.status != "pr_raised":
        return JSONResponse(
            status_code=400,
            content={"error": f"incident is at '{incident.status}', not awaiting review"},
        )

    review_cycle = build_review_cycle(db)
    if review_cycle is None:
        return JSONResponse(status_code=503, content={"error": "PR/review step is not configured"})

    review_cycle.reject(incident, pull_request, feedback_notes)
    db.commit()

    event_bus = EventBus(request.app.state.redis)
    await event_bus.publish(
        "pr_rejected", {"incident_id": str(incident.id), "feedback_notes": feedback_notes}
    )
    logger.info("PR %s rejected for incident %s: %s", pull_request.id, incident.id, feedback_notes)

    return {"status": "rejected", "incident_status": incident.status}
