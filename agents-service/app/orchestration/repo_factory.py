import logging
import os

from sqlalchemy.orm import Session

from app.agents.watchdog import WatchDogAgent
from app.integrations.github_client import GitHubClient
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.orchestration.review_cycle import ReviewCycle

logger = logging.getLogger("agents_service.repo_factory")


def build_review_and_watchdog(session: Session) -> tuple[ReviewCycle | None, WatchDogAgent | None]:
    """Builds the PR/review/deploy step against a real GitHub repo when a
    GitHub App is configured; otherwise, unless explicitly disabled via
    `USE_FAKE_GITHUB=false`, falls back to an in-process fake repo
    (`scripts/local_fake_repo.py`) so `ReviewCycle`/`WatchDogAgent` still run
    for real — genuine merge/KB-write/state-transition logic — with only the
    GitHub transport faked. Shared by `worker.py` (raising PRs) and
    `api/pull_requests.py` (approving/rejecting them from the review UI) so
    both talk to a consistently-configured repo. This is a local/manual-
    testing convenience only; it never runs in production (GitHub App config
    is always present there)."""
    owner = os.environ.get("GITHUB_OWNER")
    repo_name = os.environ.get("GITHUB_REPO")
    installation_id = os.environ.get("GITHUB_APP_INSTALLATION_ID")
    base_branch = os.environ.get("DEPLOY_BASE_BRANCH", "main")
    github_client = GitHubClient()

    if owner and repo_name and installation_id:
        repo = github_client.for_installation(int(installation_id)).get_repo(f"{owner}/{repo_name}")
        logger.info("Using real GitHub repo %s/%s for PR/review/deploy", owner, repo_name)
    elif os.environ.get("USE_FAKE_GITHUB", "true").lower() != "false":
        from scripts.local_fake_repo import LocalFakeRepo

        repo = LocalFakeRepo()
        logger.info(
            "GITHUB_OWNER/GITHUB_REPO/GITHUB_APP_INSTALLATION_ID not fully set — using an "
            "in-process fake repo for PR/review/deploy (local testing only, USE_FAKE_GITHUB=true)"
        )
    else:
        logger.info(
            "GitHub App not configured and USE_FAKE_GITHUB=false — incidents will stop at "
            "sandbox validation (no PR/review/deploy step)"
        )
        return None, None

    review_cycle = ReviewCycle(
        session, github_client, repo, IncidentHistoryRepository(session), base_branch
    )
    watchdog = WatchDogAgent(session, github_client, repo, ref=base_branch)
    return review_cycle, watchdog
