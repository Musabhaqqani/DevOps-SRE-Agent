import pytest
from app.models.incident import Incident
from app.orchestration.incident_workflow import InvalidTransitionError, transition

VALID_PATH = [
    "received",
    "analyzing",
    "fix_proposed",
    "validating",
    "pr_raised",
    "reviewed",
    "deploying",
    "resolved",
]


def make_incident(status: str = "received") -> Incident:
    incident = Incident(service="video-streaming-app-backend")
    incident.status = status
    return incident


def test_happy_path_transitions_succeed_in_order():
    incident = make_incident()
    for target in VALID_PATH[1:]:
        transition(incident, target)
        assert incident.status == target


def test_resolved_sets_resolved_at():
    incident = make_incident("deploying")
    transition(incident, "resolved")
    assert incident.resolved_at is not None


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("validating", "fix_proposed"),
        ("reviewed", "fix_proposed"),
    ],
)
def test_failure_loop_edges_are_valid(start, target):
    incident = make_incident(start)
    transition(incident, target)
    assert incident.status == target


@pytest.mark.parametrize("start", ["validating", "reviewed"])
def test_escalation_sets_escalated_at(start):
    incident = make_incident(start)
    transition(incident, "escalated")
    assert incident.status == "escalated"
    assert incident.escalated_at is not None


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("deploying", "analyzing"),
        ("deploying", "fix_proposed"),
    ],
)
def test_deploy_failure_routing_edges_are_valid(start, target):
    incident = make_incident(start)
    transition(incident, target)
    assert incident.status == target


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("received", "fix_proposed"),
        ("received", "resolved"),
        ("analyzing", "validating"),
        ("fix_proposed", "pr_raised"),
        ("pr_raised", "deploying"),
        ("resolved", "analyzing"),
        ("escalated", "analyzing"),
        ("analyzing", "escalated"),
    ],
)
def test_invalid_transitions_raise(start, target):
    incident = make_incident(start)
    with pytest.raises(InvalidTransitionError):
        transition(incident, target)
    assert incident.status == start
