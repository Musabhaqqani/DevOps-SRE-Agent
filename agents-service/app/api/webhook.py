import hashlib
import hmac
import json
import logging
import os
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.db import get_db
from app.models.alert_signal import AlertSignal
from app.models.incident import Incident
from app.orchestration import incident_workflow
from app.orchestration.event_bus import EventBus

logger = logging.getLogger("agents_service.webhook")
router = APIRouter()

CODE_RELATED_TAG = "code-related"
OPEN_STATUSES_EXCLUDED = ("resolved", "escalated")
REQUIRED_FIELDS = ("alert_rule_id", "alert_rule_tags", "service", "severity", "fired_at", "raw")


def verify_signature(secret: str, body: bytes, signature: str | None) -> bool:
    if not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _parse_fired_at(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


async def ingest_signoz_alert(payload: dict, db: Session, redis) -> dict:
    """The actual alert-intake logic (FR-001, FR-002, FR-003, FR-022), split
    out from the HTTP handler so `/dev/simulate-incident` (app/api/dev_tools.py)
    can drive the exact same dedup/persist/publish path a real, signature-
    verified SigNoz webhook would — rather than a second, divergent
    implementation. `payload` is assumed already validated/shaped like a real
    alert; the caller is responsible for that (signature verification for the
    real webhook, or construction from real fake-signoz evidence for the dev
    trigger)."""
    alert = AlertSignal(
        signoz_alert_rule_id=payload["alert_rule_id"],
        severity=payload["severity"],
        fired_at=_parse_fired_at(payload["fired_at"]),
        raw_payload=payload["raw"],
    )

    if CODE_RELATED_TAG not in (payload.get("alert_rule_tags") or []):
        db.add(alert)
        db.commit()
        logger.info(
            "Ignored alert %s for %s — not tagged code-related",
            payload["alert_rule_id"],
            payload["service"],
        )
        return {"ignored": True, "reason": "not tagged code-related"}

    service = payload["service"]
    # Dedup target: an already-open Incident for the same service absorbs this
    # signal rather than starting a second concurrent investigation (FR-022,
    # data-model.md's Validation Rules Summary).
    existing_incident = db.scalars(
        select(Incident)
        .where(Incident.service == service, Incident.status.notin_(OPEN_STATUSES_EXCLUDED))
        .order_by(Incident.created_at.desc())
    ).first()

    deduplicated = existing_incident is not None
    incident = existing_incident or Incident(service=service)
    if existing_incident is None:
        incident_workflow.initialize(incident)
        db.add(incident)
        db.flush()

    alert.incident_id = incident.id
    db.add(alert)
    db.commit()

    if not deduplicated:
        event_bus = EventBus(redis)
        await event_bus.publish("incident_created", {"incident_id": str(incident.id)})
        logger.info("Incident %s created for %s (alert %s)", incident.id, service, alert.signoz_alert_rule_id)
    else:
        logger.info(
            "Alert %s deduplicated into existing incident %s for %s",
            alert.signoz_alert_rule_id,
            incident.id,
            service,
        )

    return {"incident_id": str(incident.id), "deduplicated": deduplicated}


@router.post("/webhooks/signoz")
async def receive_signoz_alert(request: Request, db: Session = Depends(get_db)):
    """Implements contracts/signoz-webhook.md. Signature MUST be verified
    before anything is persisted."""
    body = await request.body()
    secret = os.environ["SIGNOZ_WEBHOOK_SECRET"]
    if not verify_signature(secret, body, request.headers.get("X-Signoz-Signature")):
        logger.warning("Rejected SigNoz webhook delivery: invalid signature")
        return JSONResponse(status_code=401, content={"error": "invalid signature"})

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        logger.warning("Rejected SigNoz webhook delivery: malformed JSON body")
        return JSONResponse(status_code=400, content={"error": "malformed JSON body"})

    missing = [field for field in REQUIRED_FIELDS if field not in payload]
    if missing:
        logger.warning("Rejected SigNoz webhook delivery: missing field(s) %s", missing)
        return JSONResponse(
            status_code=400, content={"error": f"missing required field(s): {', '.join(missing)}"}
        )

    result = await ingest_signoz_alert(payload, db, request.app.state.redis)
    status_code = 200 if result.get("ignored") else 202
    return JSONResponse(status_code=status_code, content=result)
