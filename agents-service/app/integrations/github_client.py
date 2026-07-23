import os
from dataclasses import dataclass
from typing import Any, Protocol

from github import Auth, Github, GithubIntegration


@dataclass
class PullRequestInfo:
    number: int
    url: str


class RepoHandle(Protocol):
    """Minimal surface `GitHubClient`'s PR/workflow methods need from a
    PyGithub `Repository` — real PyGithub objects satisfy this by
    structure; tests substitute a fake so these methods are testable
    without a real GitHub App credential/network call (Constitution
    Principle II)."""

    def create_pull(self, *, title: str, body: str, head: str, base: str) -> Any: ...
    def get_pull(self, number: int) -> Any: ...
    def get_workflow(self, file_name: str) -> Any: ...


class GitHubClient:
    """PyGithub wrapper authenticated as a GitHub App scoped to
    `contents:write` + `pull_requests:write` only (research.md §5) — no
    permission to push to or manage protection on a protected branch, so
    FR-024 is enforced by the credential itself, not application logic.

    Credentials are read lazily, on `for_installation()`, not at
    construction — the PR/workflow methods below don't touch them at all
    (they operate purely on the `repo: RepoHandle` passed in), so a
    `GitHubClient()` instance is constructible and usable against a fake
    `RepoHandle` (e.g. a local testing stand-in) with no GitHub App
    configured at all."""

    def __init__(self) -> None:
        self._integration: GithubIntegration | None = None

    def for_installation(self, installation_id: int) -> Github:
        if self._integration is None:
            app_id = os.environ["GITHUB_APP_ID"]
            private_key = os.environ["GITHUB_APP_PRIVATE_KEY"]
            self._integration = GithubIntegration(auth=Auth.AppAuth(app_id, private_key))
        return self._integration.get_github_for_installation(installation_id)

    def open_pull_request(
        self, repo: RepoHandle, *, head: str, base: str, title: str, body: str
    ) -> PullRequestInfo:
        """Opens a PR for a validated Fix Proposal (FR-014). Never pushes
        directly to `base` — this only ever creates a PR against it, and the
        credential itself has no protected-branch push permission (FR-024)."""
        pr = repo.create_pull(title=title, body=body, head=head, base=base)
        return PullRequestInfo(number=pr.number, url=pr.html_url)

    def merge_pull_request(self, repo: RepoHandle, pr_number: int) -> str | None:
        """Merges an approved PR through the normal PR-merge path (subject to
        whatever branch protection rules `base` already has) — not a direct
        push, so FR-024 still holds. Returns the merge commit sha, if the
        repo exposes one, so callers can track exactly what's now deployed."""
        pr = repo.get_pull(pr_number)
        result = pr.merge()
        if not result.merged:
            raise RuntimeError(f"GitHub refused to merge PR #{pr_number}: {result.message}")
        return getattr(pr, "merge_commit_sha", None)

    def trigger_workflow(
        self, repo: RepoHandle, workflow_file: str, ref: str, inputs: dict[str, str]
    ) -> None:
        """Dispatches a GitHub Actions workflow (used by the WatchDog agent to
        kick off `deploy-dev.yml`, FR-018)."""
        workflow = repo.get_workflow(workflow_file)
        dispatched = workflow.create_dispatch(ref=ref, inputs=inputs)
        if not dispatched:
            raise RuntimeError(f"Failed to dispatch workflow {workflow_file}")
