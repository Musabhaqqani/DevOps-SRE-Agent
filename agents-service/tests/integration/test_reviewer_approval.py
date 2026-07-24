from app.integrations.github_client import GitHubClient
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.knowledge_base_entry import KnowledgeBaseEntry
from app.orchestration.review_cycle import ReviewCycle
from sqlalchemy import select

from tests.integration.fakes import FakeRepo
from tests.integration.pr_fixtures import ROOT_CAUSE_SUMMARY, make_validated_fix


def _build_cycle(db_session, repo):
    return ReviewCycle(
        db_session,
        github_client=GitHubClient(),
        repo=repo,
        incident_history=IncidentHistoryRepository(db_session),
    )


def test_approval_records_decision_and_writes_knowledge_base_entry(db_session):
    incident, fix_proposal = make_validated_fix(db_session)
    repo = FakeRepo()
    cycle = _build_cycle(db_session, repo)
    pull_request = cycle.raise_pr(incident, fix_proposal)

    merge_sha = cycle.approve(incident, pull_request, rationale="Looks good.")

    assert pull_request.review_decision == "approved"
    assert pull_request.review_rationale == "Looks good."
    assert pull_request.feedback_notes is None
    assert pull_request.merged_at is not None
    assert incident.status == "reviewed"
    assert merge_sha is not None

    kb_entries = db_session.scalars(
        select(KnowledgeBaseEntry).where(KnowledgeBaseEntry.incident_id == incident.id)
    ).all()
    assert len(kb_entries) == 1
    assert kb_entries[0].entry_type == "incident_history"
    assert kb_entries[0].outcome == "approved"
    assert kb_entries[0].summary == ROOT_CAUSE_SUMMARY

    # The PR must actually have been merged through the merge path (FR-024 —
    # never a direct push), not just marked approved in our own records.
    assert repo.get_pull(pull_request.github_pr_number).merge_commit_sha == merge_sha


def test_approval_uses_a_default_rationale_when_none_given(db_session):
    incident, fix_proposal = make_validated_fix(db_session)
    repo = FakeRepo()
    cycle = _build_cycle(db_session, repo)
    pull_request = cycle.raise_pr(incident, fix_proposal)

    cycle.approve(incident, pull_request)

    assert pull_request.review_rationale == "Approved via the review UI."


def test_state_history_shows_the_approval_path_stopping_at_reviewed(db_session):
    incident, fix_proposal = make_validated_fix(db_session)
    repo = FakeRepo()
    cycle = _build_cycle(db_session, repo)
    pull_request = cycle.raise_pr(incident, fix_proposal)

    cycle.approve(incident, pull_request, rationale="Looks good.")

    statuses = [entry.status for entry in incident.state_transitions]
    assert statuses[-2:] == ["pr_raised", "reviewed"]


def test_start_build_transitions_a_reviewed_incident_to_deploying(db_session):
    incident, fix_proposal = make_validated_fix(db_session)
    repo = FakeRepo()
    cycle = _build_cycle(db_session, repo)
    pull_request = cycle.raise_pr(incident, fix_proposal)
    cycle.approve(incident, pull_request, rationale="Looks good.")

    cycle.start_build(incident)

    assert incident.status == "deploying"
    statuses = [entry.status for entry in incident.state_transitions]
    assert statuses[-3:] == ["pr_raised", "reviewed", "deploying"]
