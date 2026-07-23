from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow

ROOT_CAUSE_SUMMARY = (
    "video-streaming-app-backend: 2 log signal(s) gathered, 1 related code node(s), "
    "3 dependency edge(s) inspected, 0 similar prior incident(s) considered."
)


def make_validated_fix(
    db_session, *, validation_result: str = "passed"
) -> tuple[Incident, FixProposal]:
    """Builds an Incident + FixProposal already through `analyzing ->
    fix_proposed -> validating`, as `IncidentCycle` would leave them right
    before handing off to `ReviewCycle` — the fixture Phase 4's tests start
    from (per the Independent Test in tasks.md: 'a validated Fix Proposal...
    fed into the review step')."""
    incident = Incident(service="video-streaming-app-backend")
    incident_workflow.initialize(incident)
    incident.root_cause_summary = ROOT_CAUSE_SUMMARY
    incident_workflow.transition(incident, "analyzing")
    incident_workflow.transition(incident, "fix_proposed")
    db_session.add(incident)
    db_session.flush()

    sandbox = Sandbox(
        incident_id=incident.id,
        container_ref="fake-sandbox",
        source_commit="deadbeef",
        status="ready",
    )
    db_session.add(sandbox)
    db_session.flush()

    incident_workflow.transition(incident, "validating")
    fix_proposal = FixProposal(
        incident_id=incident.id,
        attempt_number=1,
        diff="--- a/app.js\n+++ b/app.js\n",
        sandbox_id=sandbox.id,
        validation_result=validation_result,
    )
    db_session.add(fix_proposal)
    db_session.flush()
    return incident, fix_proposal
