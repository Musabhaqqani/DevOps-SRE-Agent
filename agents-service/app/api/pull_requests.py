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
from app.orchestration.repo_factory import build_review_and_watchdog

logger = logging.getLogger("agents_service.pull_requests")
router = APIRouter()


def _isoformat(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _pr_context(db: Session, pull_request: PullRequest) -> tuple[FixProposal, Incident]:
    fix_proposal = db.get(FixProposal, pull_request.fix_proposal_id)
    incident = db.get(Incident, fix_proposal.incident_id)
    return fix_proposal, incident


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
    result = []
    for pull_request in pull_requests:
        fix_proposal, incident = _pr_context(db, pull_request)
        result.append(_serialize(pull_request, fix_proposal, incident))
    return result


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
    merges the (mocked) PR and writes the Knowledge Base entry — fast, no
    sleeps. Deliberately does NOT create a Deployment or kick off a build:
    merging and deploying are two separate human decisions now, so the
    incident is left at `reviewed` until a human separately calls
    `/trigger-build` (below)."""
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

    review_cycle, _watchdog = build_review_and_watchdog(db)
    if review_cycle is None:
        return JSONResponse(status_code=503, content={"error": "PR/review step is not configured"})

    review_cycle.approve(incident, pull_request, rationale)
    db.commit()
    logger.info("PR %s approved for incident %s", pull_request.id, incident.id)

    return {"status": "approved", "incident_status": incident.status}


@router.post("/pull-requests/{pull_request_id}/trigger-build")
async def trigger_build(
    pull_request_id: uuid.UUID, request: Request, db: Session = Depends(get_db)
) -> dict:
    """A human clicking "Trigger build" once a PR is merged (`reviewed`) —
    the second, separate decision after approving: creates the Deployment
    record and hands off to the worker (via the `build_triggered` event) to
    run the mock DevOps pipeline, which does take real time to progress
    through its stages."""
    pull_request = db.get(PullRequest, pull_request_id)
    if pull_request is None:
        raise HTTPException(status_code=404, detail="pull request not found")

    fix_proposal, incident = _pr_context(db, pull_request)
    if incident.status != "reviewed" or pull_request.review_decision != "approved":
        return JSONResponse(
            status_code=400,
            content={"error": f"incident is at '{incident.status}', not ready to build"},
        )

    review_cycle, watchdog = build_review_and_watchdog(db)
    if review_cycle is None or watchdog is None:
        return JSONResponse(status_code=503, content={"error": "PR/review step is not configured"})

    review_cycle.start_build(incident)
    deployment = watchdog.deploy(incident, pull_request)
    db.commit()

    event_bus = EventBus(request.app.state.redis)
    await event_bus.publish(
        "build_triggered", {"incident_id": str(incident.id), "deployment_id": str(deployment.id)}
    )
    logger.info(
        "Build triggered for incident %s (PR %s, deployment %s)",
        incident.id,
        pull_request.id,
        deployment.id,
    )

    return {
        "status": "build_triggered",
        "incident_status": incident.status,
        "deployment_id": str(deployment.id),
    }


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

    review_cycle, _watchdog = build_review_and_watchdog(db)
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
