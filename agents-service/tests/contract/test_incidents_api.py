import uuid

from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow


def _make_incident(db_session, service: str = "video-streaming-app-backend") -> Incident:
    incident = Incident(service=service)
    incident_workflow.initialize(incident)
    db_session.add(incident)
    db_session.commit()
    return incident


def test_list_incidents_reflects_persisted_state(client, db_session):
    incident = _make_incident(db_session)

    response = client.get("/incidents")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == str(incident.id)
    assert body[0]["status"] == "received"
    assert body[0]["pull_request_url"] is None


def test_get_incident_detail_includes_state_history(client, db_session):
    incident = _make_incident(db_session)
    incident_workflow.transition(incident, "analyzing")
    db_session.commit()

    response = client.get(f"/incidents/{incident.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "analyzing"
    assert [entry["status"] for entry in body["state_history"]] == ["received", "analyzing"]
    assert body["fix_proposals"] == []
    assert body["pull_request"] is None
    assert body["deployment"] is None


def test_get_incident_detail_surfaces_evidence_and_attempt_diffs(client, db_session):
    incident = _make_incident(db_session)
    incident_workflow.transition(incident, "analyzing")
    incident.evidence = {
        "logs": [{"message": "TypeError: Cannot read properties of undefined (reading 'id')"}],
        "context": {"matched_nodes": []},
        "dependencies": {"upstream": [], "downstream": []},
        "similar_incidents": [],
    }
    incident_workflow.transition(incident, "fix_proposed")
    db_session.flush()

    sandbox = Sandbox(
        incident_id=incident.id, container_ref="fake", source_commit="deadbeef", status="ready"
    )
    db_session.add(sandbox)
    db_session.flush()

    fix_proposal = FixProposal(
        incident_id=incident.id,
        attempt_number=1,
        diff="# fix proposal for video-streaming-app-backend\n",
        sandbox_id=sandbox.id,
        validation_result="failed_repro",
        validation_notes="git: not found",
    )
    db_session.add(fix_proposal)
    db_session.commit()

    response = client.get(f"/incidents/{incident.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["evidence"]["logs"][0]["message"].startswith("TypeError")
    assert len(body["fix_proposals"]) == 1
    assert body["fix_proposals"][0]["diff"] == fix_proposal.diff
    assert body["fix_proposals"][0]["validation_notes"] == "git: not found"


def test_evidence_is_null_before_analysis_completes(client, db_session):
    incident = _make_incident(db_session)

    response = client.get(f"/incidents/{incident.id}")

    assert response.status_code == 200
    assert response.json()["evidence"] is None


def test_get_unknown_incident_returns_404(client):
    response = client.get(f"/incidents/{uuid.uuid4()}")

    assert response.status_code == 404


def test_state_history_shows_reviewed_to_fix_proposed_on_rejection(client, db_session):
    incident = _make_incident(db_session)
    path = ("analyzing", "fix_proposed", "validating", "pr_raised", "reviewed", "fix_proposed")
    for target in path:
        incident_workflow.transition(incident, target)
    db_session.commit()

    response = client.get(f"/incidents/{incident.id}")

    assert response.status_code == 200
    body = response.json()
    statuses = [entry["status"] for entry in body["state_history"]]
    assert statuses == [
        "received",
        "analyzing",
        "fix_proposed",
        "validating",
        "pr_raised",
        "reviewed",
        "fix_proposed",
    ]
    # Every consecutive pair in the history must be a real edge in the state
    # diagram — no transition ever appears that `transition()` wouldn't allow
    # (data-model.md's state diagram, FR-023).
    for before, after in zip(statuses, statuses[1:], strict=False):
        assert after in incident_workflow.TRANSITIONS[before]
