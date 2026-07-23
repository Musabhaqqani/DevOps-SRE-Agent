import hashlib
import hmac
import json

from app.models.alert_signal import AlertSignal
from app.models.incident import Incident

from tests.conftest import SIGNOZ_WEBHOOK_SECRET

CODE_RELATED_PAYLOAD = {
    "alert_rule_id": "upload-5xx-rate",
    "alert_rule_tags": ["code-related"],
    "service": "video-streaming-app-backend",
    "severity": "critical",
    "fired_at": "2026-07-21T12:00:00Z",
    "raw": {"source": "signoz"},
}


def _sign(body: bytes) -> str:
    return hmac.new(SIGNOZ_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


def _post(client, payload, signature=None):
    body = json.dumps(payload).encode()
    headers = {
        "Content-Type": "application/json",
        "X-Signoz-Signature": signature if signature is not None else _sign(body),
    }
    return client.post("/webhooks/signoz", content=body, headers=headers)


def test_valid_signature_and_code_related_tag_creates_incident(client, db_session):
    response = _post(client, CODE_RELATED_PAYLOAD)

    assert response.status_code == 202
    body = response.json()
    assert body["deduplicated"] is False
    assert body["incident_id"]

    incidents = db_session.query(Incident).all()
    assert len(incidents) == 1
    assert str(incidents[0].id) == body["incident_id"]
    assert incidents[0].status == "received"
    assert db_session.query(AlertSignal).count() == 1


def test_valid_signature_and_non_code_related_tag_is_ignored(client, db_session):
    payload = {**CODE_RELATED_PAYLOAD, "alert_rule_tags": ["latency"]}

    response = _post(client, payload)

    assert response.status_code == 200
    assert response.json() == {"ignored": True, "reason": "not tagged code-related"}
    assert db_session.query(Incident).count() == 0
    assert db_session.query(AlertSignal).count() == 1


def test_invalid_signature_is_rejected(client, db_session):
    response = _post(client, CODE_RELATED_PAYLOAD, signature="not-a-real-signature")

    assert response.status_code == 401
    assert db_session.query(Incident).count() == 0
    assert db_session.query(AlertSignal).count() == 0


def test_missing_signature_is_rejected(client, db_session):
    body = json.dumps(CODE_RELATED_PAYLOAD).encode()

    response = client.post(
        "/webhooks/signoz", content=body, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 401
    assert db_session.query(Incident).count() == 0


def test_second_alert_for_same_service_while_open_is_deduplicated(client, db_session):
    first = _post(client, CODE_RELATED_PAYLOAD)
    incident_id = first.json()["incident_id"]

    second = _post(client, CODE_RELATED_PAYLOAD)

    assert second.status_code == 202
    body = second.json()
    assert body["deduplicated"] is True
    assert body["incident_id"] == incident_id
    assert db_session.query(Incident).count() == 1
    assert db_session.query(AlertSignal).count() == 2
