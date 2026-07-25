import base64
import hashlib
import hmac
import json

from app.models.alert_signal import AlertSignal
from app.models.incident import Incident

from tests.conftest import (
    SIGNOZ_WEBHOOK_BASIC_AUTH_PASSWORD,
    SIGNOZ_WEBHOOK_BASIC_AUTH_USER,
    SIGNOZ_WEBHOOK_SECRET,
)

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


def _basic_auth_header(username: str, password: str) -> str:
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return f"Basic {token}"


def test_valid_basic_auth_with_no_signature_is_accepted(client, db_session):
    """Real SigNoz alert-rule deliveries can only send Basic Auth (research.md
    §9) — no signature at all, since Alertmanager never computes one."""
    body = json.dumps(CODE_RELATED_PAYLOAD).encode()

    response = client.post(
        "/webhooks/signoz",
        content=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": _basic_auth_header(
                SIGNOZ_WEBHOOK_BASIC_AUTH_USER, SIGNOZ_WEBHOOK_BASIC_AUTH_PASSWORD
            ),
        },
    )

    assert response.status_code == 202
    assert db_session.query(Incident).count() == 1


def test_invalid_basic_auth_with_no_signature_is_rejected(client, db_session):
    body = json.dumps(CODE_RELATED_PAYLOAD).encode()

    response = client.post(
        "/webhooks/signoz",
        content=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": _basic_auth_header("wrong-user", "wrong-password"),
        },
    )

    assert response.status_code == 401
    assert db_session.query(Incident).count() == 0


def _post_alertmanager(client, payload):
    body = json.dumps(payload).encode()
    headers = {
        "Content-Type": "application/json",
        "Authorization": _basic_auth_header(
            SIGNOZ_WEBHOOK_BASIC_AUTH_USER, SIGNOZ_WEBHOOK_BASIC_AUTH_PASSWORD
        ),
    }
    return client.post("/webhooks/signoz", content=body, headers=headers)


ALERTMANAGER_PAYLOAD = {
    "version": "4",
    "status": "firing",
    "receiver": "RCA",
    "commonLabels": {"alertname": "CPU spike", "severity": "critical"},
    "alerts": [
        {
            "status": "firing",
            "labels": {
                "alertname": "CPU spike",
                "ruleId": "019f98c7-3abb-7253-9a29-72311661b01c",
                "severity": "critical",
            },
            "annotations": {"summary": "CPU spike detected"},
            "startsAt": "2026-07-25T10:19:01.123456789Z",
            "endsAt": "0001-01-01T00:00:00Z",
        }
    ],
}


def test_real_alertmanager_shaped_delivery_creates_an_incident(client, db_session):
    """A real SigNoz alert rule can only authenticate with Basic Auth and can
    only send Alertmanager's shape — this is what a genuine delivery to the
    dedicated "RCA" channel actually looks like."""
    response = _post_alertmanager(client, ALERTMANAGER_PAYLOAD)

    assert response.status_code == 202
    body = response.json()
    assert body["incident_id"]

    incidents = db_session.query(Incident).all()
    assert len(incidents) == 1
    assert incidents[0].service == "video-streaming-app-backend"

    alert = db_session.query(AlertSignal).one()
    assert alert.signoz_alert_rule_id == "019f98c7-3abb-7253-9a29-72311661b01c"
    assert alert.severity == "critical"


def test_alertmanager_resolved_notification_is_ignored(client, db_session):
    payload = {**ALERTMANAGER_PAYLOAD, "status": "resolved"}

    response = _post_alertmanager(client, payload)

    assert response.status_code == 200
    assert response.json() == {"ignored": True, "reason": "resolved notification"}
    assert db_session.query(Incident).count() == 0
    assert db_session.query(AlertSignal).count() == 0


def test_alertmanager_batch_uses_only_the_first_alert(client, db_session):
    payload = {
        **ALERTMANAGER_PAYLOAD,
        "alerts": [
            ALERTMANAGER_PAYLOAD["alerts"][0],
            {
                "status": "firing",
                "labels": {"alertname": "Memory spike", "ruleId": "some-other-rule"},
                "annotations": {},
                "startsAt": "2026-07-25T10:20:00Z",
            },
        ],
    }

    response = _post_alertmanager(client, payload)

    assert response.status_code == 202
    alert = db_session.query(AlertSignal).one()
    assert alert.signoz_alert_rule_id == "019f98c7-3abb-7253-9a29-72311661b01c"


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
