from app.integrations.github_client import GitHubClient
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.orchestration.review_cycle import ReviewCycle

from tests.integration.fakes import FakeRepo
from tests.integration.pr_fixtures import ROOT_CAUSE_SUMMARY, make_validated_fix


def test_passed_fix_proposal_results_in_a_pr_with_incident_id_and_root_cause(db_session):
    incident, fix_proposal = make_validated_fix(db_session)
    repo = FakeRepo()
    cycle = ReviewCycle(
        db_session,
        github_client=GitHubClient(),
        repo=repo,
        incident_history=IncidentHistoryRepository(db_session),
    )

    pull_request = cycle.raise_pr(incident, fix_proposal)

    assert len(repo.created_pulls) == 1
    created = repo.created_pulls[0]
    assert str(incident.id) in created.body
    assert ROOT_CAUSE_SUMMARY in created.body
    assert created.base == "main"

    assert pull_request.github_pr_number == created.number
    assert pull_request.github_pr_url == created.html_url
    assert pull_request.review_decision is None
    assert incident.status == "pr_raised"
