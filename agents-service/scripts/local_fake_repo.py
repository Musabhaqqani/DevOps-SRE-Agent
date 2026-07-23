"""A local, in-process stand-in for a real GitHub repo, for local/manual
testing only — implements the same surface `integrations/github_client.py`'s
`RepoHandle` protocol expects from a real PyGithub `Repository`
(`create_pull`, `get_pull`, `get_workflow`), so `ReviewCycle`/`ReviewerAgent`/
`WatchDogAgent` run for real against it: real approve/reject logic, real
Knowledge Base write, real state transitions — only the GitHub transport is
faked, no network call and no GitHub App required.

Not part of the `app` package on purpose — mirrors `fake_signoz.py`'s
rationale, this never ships. worker.py falls back to this automatically when
no GitHub App is configured (`GITHUB_OWNER`/`GITHUB_REPO`/
`GITHUB_APP_INSTALLATION_ID`) and `USE_FAKE_GITHUB` isn't set to `false`.
"""

import itertools
import logging

logger = logging.getLogger("agents_worker.local_fake_repo")

_pr_numbers = itertools.count(1)


class LocalFakeMergeResult:
    def __init__(self, merged: bool, message: str = "") -> None:
        self.merged = merged
        self.message = message


class LocalFakePullRequest:
    def __init__(self, number: int, title: str, body: str, head: str, base: str) -> None:
        self.number = number
        self.title = title
        self.body = body
        self.head = head
        self.base = base
        self.html_url = f"local-fake-github://pulls/{number}"
        self.merge_commit_sha: str | None = None

    def merge(self) -> LocalFakeMergeResult:
        self.merge_commit_sha = f"fake-merge-{self.number:06d}"
        logger.info("[fake-github] merged PR #%s (%s)", self.number, self.title)
        return LocalFakeMergeResult(merged=True)


class LocalFakeWorkflow:
    def create_dispatch(self, ref: str, inputs: dict[str, str]) -> bool:
        logger.info("[fake-github] dispatched deploy-dev.yml ref=%s inputs=%s", ref, inputs)
        return True


class LocalFakeRepo:
    def __init__(self) -> None:
        self._pulls: dict[int, LocalFakePullRequest] = {}
        self._workflow = LocalFakeWorkflow()

    def create_pull(
        self, *, title: str, body: str, head: str, base: str
    ) -> LocalFakePullRequest:
        pr = LocalFakePullRequest(next(_pr_numbers), title, body, head, base)
        self._pulls[pr.number] = pr
        logger.info("[fake-github] opened PR #%s: %s", pr.number, title)
        return pr

    def get_pull(self, number: int) -> LocalFakePullRequest:
        # PRs are opened by agents-worker but approved/rejected/merged from a
        # separate agents-api request — a different process, so a different
        # LocalFakeRepo instance with no memory of the PR being created.
        # That's fine: the real state of record is the `pull_requests` table
        # in Postgres, not this in-memory fake, so lazily materializing a
        # stub here (rather than KeyError-ing) is correct, not a shortcut.
        if number not in self._pulls:
            self._pulls[number] = LocalFakePullRequest(number, title="", body="", head="", base="")
        return self._pulls[number]

    def get_workflow(self, file_name: str) -> LocalFakeWorkflow:
        return self._workflow
