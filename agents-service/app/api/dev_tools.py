import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.webhook import CODE_RELATED_TAG, ingest_signoz_alert
from app.integrations.db import get_db
from app.integrations.signoz_client import SignozClient

logger = logging.getLogger("agents_service.dev_tools")
router = APIRouter()

# fake-signoz (scripts/fake_signoz.py) only ever describes this one service —
# it's a stand-in for a real SigNoz instance, not a general log store.
SIMULATED_SERVICE = "video-streaming-app-backend"


@router.post("/dev/simulate-incident")
async def simulate_incident(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    """Test-only trigger behind the Incidents page's "Simulate an incident"
    button: builds a real, HMAC-signed-equivalent SigNoz alert straight from
    whatever fake-signoz is currently serving for SIMULATED_SERVICE, and
    ingests it through the exact same path a real webhook delivery would
    (app.api.webhook.ingest_signoz_alert) — so the incident this creates
    investigates a real, reproducible bug (routes/uploadRoute.js) using real
    log evidence, not a fabricated one, letting a demo run the full RCA ->
    Fixer -> sandbox -> PR pipeline from the UI without hand-signing a
    webhook payload via curl."""
    logger.info("Simulate-incident triggered for %s", SIMULATED_SERVICE)
    now = datetime.now(UTC)
    client = SignozClient()
    logs = client.fetch_logs(SIMULATED_SERVICE, since=now - timedelta(hours=1), until=now)
    if not logs:
        logger.warning("Simulate-incident: no log evidence available for %s", SIMULATED_SERVICE)
        return JSONResponse(
            status_code=502,
            content={"error": "fake-signoz has no log evidence to build a test alert from"},
        )
    primary_log = logs[0]

    payload = {
        "alert_rule_id": "manual-test-trigger",
        "alert_rule_tags": [CODE_RELATED_TAG],
        "service": SIMULATED_SERVICE,
        "severity": primary_log.get("severity", "critical"),
        "fired_at": datetime.now(UTC).isoformat(),
        "raw": {"message": primary_log.get("message"), "trace": primary_log.get("trace")},
    }

    result = await ingest_signoz_alert(payload, db, request.app.state.redis)
    return JSONResponse(status_code=202, content=result)
