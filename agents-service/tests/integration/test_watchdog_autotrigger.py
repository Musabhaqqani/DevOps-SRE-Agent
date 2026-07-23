from app.agents.watchdog import WatchDogAgent
from app.integrations.github_client import GitHubClient
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.models.sandbox import Sandbox
from app.orchestration import incident_workflow

from tests.integration.fakes import FakeRepo


def test_merged_approved_pr_triggers_deploy_workflow_with_no_manual_step(db_session):
    incident = Incident(service="video-streaming-app-backend")
    incident_workflow.initialize(incident)
    for target in ("analyzing", "fix_proposed", "validating", "pr_raised", "reviewed", "deploying"):
        incident_workflow.transition(incident, target)
    db_session.add(incident)
    db_session.flush()

    sandbox = Sandbox(
        incident_id=incident.id, container_ref="fake", source_commit="deadbeef", status="ready"
    )
    db_session.add(sandbox)
    db_session.flush()

    fix_proposal = FixProposal(
        incident_id=incident.id,
        attempt_number=1,
        diff="--- a/x\n+++ b/x\n",
        sandbox_id=sandbox.id,
        validation_result="passed",
    )
    db_session.add(fix_proposal)
    db_session.flush()

    repo = FakeRepo()
    pr = repo.create_pull(title="[agents] fix", body="body", head="agents/fix", base="main")
    pr.merge()  # simulates the merge ReviewCycle already performed on approval

    pull_request = PullRequest(
        fix_proposal_id=fix_proposal.id,
        github_pr_number=pr.number,
        github_pr_url=pr.html_url,
        review_decision="approved",
    )
    db_session.add(pull_request)
    db_session.flush()

    watchdog = WatchDogAgent(db_session, GitHubClient(), repo)

    deployment = watchdog.deploy(incident, pull_request)

    # No manual pipeline operation — WatchDog itself dispatched the run
    # (FR-018), directly off the merge, with no human step in between.
    assert len(repo.workflow.dispatches) == 1
    dispatch = repo.workflow.dispatches[0]
    assert dispatch["inputs"]["deploymentId"] == str(deployment.id)
    assert deployment.status == "running"
    assert deployment.source_commit == pr.merge_commit_sha
