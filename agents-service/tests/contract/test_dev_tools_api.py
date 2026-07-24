import uuid

from app.integrations.signoz_client import SignozClient
from app.models.incident import Incident

FAKE_LOG = {
    "timestamp": "2026-07-24T00:00:00+00:00",
    "severity": "error",
    "service": "video-streaming-app-backend",
    "message": "TypeError: Cannot read properties of undefined (reading 'path')",
    "trace": "at handleUpload (/app/routes/uploadRoute.js:29:30)",
}


def test_simulate_incident_uses_real_fake_signoz_evidence_and_creates_an_incident(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(SignozClient, "fetch_logs", lambda self, service, since, until: [FAKE_LOG])

    response = client.post("/dev/simulate-incident")

    assert response.status_code == 202
    body = response.json()
    assert body["deduplicated"] is False
    assert body["incident_id"]

    incident = db_session.get(Incident, uuid.UUID(body["incident_id"]))
    assert incident.service == "video-streaming-app-backend"
    assert incident.status == "received"


def test_simulate_incident_dedupes_onto_an_already_open_incident(client, db_session, monkeypatch):
    monkeypatch.setattr(SignozClient, "fetch_logs", lambda self, service, since, until: [FAKE_LOG])

    first = client.post("/dev/simulate-incident")
    second = client.post("/dev/simulate-incident")

    assert first.json()["deduplicated"] is False
    assert second.json()["deduplicated"] is True
    assert second.json()["incident_id"] == first.json()["incident_id"]


def test_simulate_incident_reports_a_clear_error_when_fake_signoz_has_no_evidence(
    client, monkeypatch
):
    monkeypatch.setattr(SignozClient, "fetch_logs", lambda self, service, since, until: [])

    response = client.post("/dev/simulate-incident")

    assert response.status_code == 502
    assert "error" in response.json()
