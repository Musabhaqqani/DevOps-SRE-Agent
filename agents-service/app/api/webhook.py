import base64
import hashlib
import hmac
import json
import logging
import os
import re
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

# Only the Video-Streaming-App is in scope as the monitored/remediated system
# (spec.md Assumptions) — real SigNoz alert-rule labels aren't guaranteed to
# carry a service identifier (a metric-based rule may have none at all), so
# this is the default rather than a per-request guess. An explicit `service`
# label on the alert still overrides it.
SIGNOZ_MONITORED_SERVICE = "video-streaming-app-backend"


def verify_signature(secret: str, body: bytes, signature: str | None) -> bool:
    if not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_basic_auth(username: str, password: str, header_value: str | None) -> bool:
    """Alternate credential check for genuine SigNoz-originated deliveries
    (research.md §9): SigNoz's Alertmanager-based webhook notifier can only
    send HTTP Basic Auth on outgoing webhooks — it has no way to compute
    the HMAC signature `verify_signature` checks, since Alertmanager never
    sees the shared secret, only a static username/password it's configured
    with. Callers that construct and sign their own request bodies
    (`Video-Streaming-App/lib/reportIncident.js`, real crashes and
    stress-test breaches alike) keep using the signature; this path exists
    only for a real SigNoz alert rule's webhook channel."""
    if not header_value or not header_value.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(header_value.removeprefix("Basic ").strip()).decode()
    except (ValueError, UnicodeDecodeError):
        return False
    provided_user, separator, provided_password = decoded.partition(":")
    if not separator:
        return False
    return hmac.compare_digest(provided_user, username) and hmac.compare_digest(
        provided_password, password
    )


def _request_is_authenticated(body: bytes, headers) -> bool:
    secret = os.environ["SIGNOZ_WEBHOOK_SECRET"]
    if verify_signature(secret, body, headers.get("X-Signoz-Signature")):
        return True

    basic_user = os.environ.get("SIGNOZ_WEBHOOK_BASIC_AUTH_USER")
    basic_password = os.environ.get("SIGNOZ_WEBHOOK_BASIC_AUTH_PASSWORD")
    if basic_user and basic_password:
        return verify_basic_auth(basic_user, basic_password, headers.get("Authorization"))
    return False


def _parse_fired_at(value: str) -> datetime:
    # Go's RFC3339Nano (used by Alertmanager's `startsAt`) can carry up to 9
    # fractional-second digits; Python's fromisoformat only accepts up to 6
    # (microseconds) — truncate rather than fail parsing a real delivery.
    value = re.sub(r"(\.\d{6})\d+", r"\1", value)
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _normalize_signoz_payload(payload: dict) -> dict:
    """Real SigNoz alert-rule deliveries arrive in Alertmanager's generic
    webhook shape (`{status, alerts: [{labels, annotations, startsAt, ...}],
    commonLabels, ...}`) — nothing like the flat shape self-signed callers
    (`Video-Streaming-App/lib/reportIncident.js`, the stress-test platform)
    send, since those construct and HMAC-sign the body themselves. Detected
    by the presence of "alerts" and translated into the flat shape
    `ingest_signoz_alert` expects, so both paths share one ingestion
    function. Every alert rule that attaches the dedicated "RCA" webhook
    channel is, by that attachment, already opted into this pipeline — so an
    Alertmanager-shaped delivery is always treated as code-related; the
    `alert_rule_tags` gate exists for the self-signed paths, which build it
    explicitly. Alertmanager can batch several firing alerts into one
    delivery when they share group labels; this pipeline creates one
    Incident per call, so only the first alert in the batch is used —
    contracts/signoz-webhook.md documents keeping one alert rule per Incident
    concern to avoid silently dropping a batched alert."""
    if "alerts" not in payload:
        return payload

    alerts = payload.get("alerts") or []
    if not alerts:
        return {**payload, "alert_rule_tags": []}

    alert = alerts[0]
    labels = {**payload.get("commonLabels", {}), **alert.get("labels", {})}

    return {
        "alert_rule_id": labels.get("ruleId") or labels.get("alertname") or "unknown",
        "alert_rule_tags": [CODE_RELATED_TAG],
        "service": labels.get("service") or SIGNOZ_MONITORED_SERVICE,
        "severity": labels.get("severity") or "unknown",
        "fired_at": alert.get("startsAt"),
        "raw": payload,
    }


async def ingest_signoz_alert(payload: dict, db: Session, redis) -> dict:
    """The actual alert-intake logic (FR-001, FR-002, FR-003, FR-022), split
    out from the HTTP handler so it's testable independently of signature
    verification. `payload` is assumed already validated/shaped like a real
    alert; the caller (the signature-verified webhook handler below) is
    responsible for that."""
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
    """Implements contracts/signoz-webhook.md. One of two credentials MUST
    verify before anything is persisted (research.md §9): the HMAC
    signature (self-signed callers) or HTTP Basic Auth (real SigNoz alert
    rules, which can't compute a signature)."""
    body = await request.body()
    if not _request_is_authenticated(body, request.headers):
        logger.warning("Rejected SigNoz webhook delivery: invalid credentials")
        return JSONResponse(status_code=401, content={"error": "invalid credentials"})

    try:
        raw_payload = json.loads(body)
    except json.JSONDecodeError:
        logger.warning("Rejected SigNoz webhook delivery: malformed JSON body")
        return JSONResponse(status_code=400, content={"error": "malformed JSON body"})

    if raw_payload.get("status") == "resolved":
        # Alertmanager's "send_resolved" notification for an alert that
        # stopped firing — nothing for this pipeline to do with it (no
        # deploy/rollback step exists to reverse), and self-signed payloads
        # never carry a top-level "status" field, so this can't misfire on
        # that path.
        logger.info("Ignored a resolved-alert notification")
        return JSONResponse(
            status_code=200, content={"ignored": True, "reason": "resolved notification"}
        )

    payload = _normalize_signoz_payload(raw_payload)

    missing = [field for field in REQUIRED_FIELDS if field not in payload]
    if missing:
        logger.warning("Rejected SigNoz webhook delivery: missing field(s) %s", missing)
        return JSONResponse(
            status_code=400, content={"error": f"missing required field(s): {', '.join(missing)}"}
        )

    result = await ingest_signoz_alert(payload, db, request.app.state.redis)
    status_code = 200 if result.get("ignored") else 202
    return JSONResponse(status_code=status_code, content=result)
