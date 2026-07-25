from datetime import UTC, datetime

from opentelemetry import trace

from app.models.incident import Incident
from app.models.incident_state_transition import IncidentStateTransition

# Exactly the transition graph in data-model.md. `escalated` is only reachable
# from `validating`/`reviewed`, the two points where `attempt_count` is
# checked against the 3-attempt cap (FR-013) — not from every state.
TRANSITIONS: dict[str, frozenset[str]] = {
    "received": frozenset({"analyzing"}),
    "analyzing": frozenset({"fix_proposed"}),
    "fix_proposed": frozenset({"validating"}),
    "validating": frozenset({"fix_proposed", "pr_raised", "escalated"}),
    "pr_raised": frozenset({"reviewed"}),
    "reviewed": frozenset({"fix_proposed", "deploying", "escalated"}),
    "deploying": frozenset({"analyzing", "fix_proposed", "resolved"}),
    "resolved": frozenset(),
    "escalated": frozenset(),
}


class InvalidTransitionError(ValueError):
    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"Cannot transition Incident from '{current}' to '{target}'")
        self.current = current
        self.target = target


def initialize(incident: Incident) -> None:
    """Sets the starting `received` status and records it in the
    state-transition audit trail (FR-023) — `transition()` only records the
    edges it walks, so the initial state needs its own explicit record. Sets
    `status` explicitly rather than relying on it: the column's ORM-level
    default is only applied at flush time, so `incident.status` would
    otherwise still read `None` here. Call once, right after an Incident is
    created."""
    incident.status = "received"
    incident.state_transitions.append(
        IncidentStateTransition(status="received", at=datetime.now(UTC))
    )
    # incident.id isn't assigned until flush (SQLAlchemy Core `default=`
    # callables run at INSERT time, same reason `status` is set explicitly
    # above) — only `service` is reliably available here.
    trace.get_current_span().add_event(
        "incident.initialized", {"incident.service": incident.service}
    )


def transition(incident: Incident, target: str) -> None:
    """Move `incident` to `target`, raising InvalidTransitionError if that edge
    isn't in the state diagram (FR-023 — no other transition is valid)."""
    allowed = TRANSITIONS.get(incident.status, frozenset())
    if target not in allowed:
        raise InvalidTransitionError(incident.status, target)

    trace.get_current_span().add_event(
        "incident.transition",
        {"incident.id": str(incident.id), "from_status": incident.status, "to_status": target},
    )
    now = datetime.now(UTC)
    incident.status = target
    incident.updated_at = now
    incident.state_transitions.append(IncidentStateTransition(status=target, at=now))
    if target == "escalated":
        incident.escalated_at = now
    elif target == "resolved":
        incident.resolved_at = now
