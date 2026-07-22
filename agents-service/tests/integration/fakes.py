import uuid
from datetime import datetime
from typing import Any

from app.integrations.signoz_client import SignozClient
from app.knowledge_base.graphify_client import GraphifyClient
from app.models.incident import Incident
from app.models.sandbox import Sandbox


class FakeSignozClient(SignozClient):
    """Stands in for a real SigNoz API call so RCA tests don't need live
    infra — same constitution-driven rationale as the fake sandbox below."""

    def __init__(self, logs: list[dict[str, Any]] | None = None) -> None:
        self._logs = logs or []

    def fetch_logs(self, service: str, since: datetime, until: datetime) -> list[dict[str, Any]]:
        return self._logs


class FakeGraphifyClient(GraphifyClient):
    """A GraphifyClient pre-loaded with an in-memory graph, skipping the real
    tree-sitter extraction/build step entirely."""

    def __init__(self, graph) -> None:
        self._checkout_path = None
        self._graph = graph


class ScriptedSandboxHandle:
    """A fake sandbox whose `run()` responses are scripted per call, so
    integration tests can drive a specific validation outcome (apply/repro/
    suite exit codes + output) without a real Docker daemon (Constitution
    Principle II)."""

    def __init__(self, responses: list[tuple[int, str]]) -> None:
        self._responses = list(responses)
        self.commands: list[tuple] = []

    def write_file(self, path: str, content: str) -> None:
        self.commands.append(("write_file", path, content))

    def run(self, command: str) -> tuple[int, str]:
        self.commands.append(("run", command))
        return self._responses.pop(0)


class FakeMergeResult:
    def __init__(self, merged: bool, message: str = "") -> None:
        self.merged = merged
        self.message = message


class FakePyGithubPullRequest:
    """Stands in for a real PyGithub `PullRequest` object, the return type of
    `repo.create_pull()`/`repo.get_pull()`."""

    def __init__(
        self,
        number: int,
        html_url: str,
        title: str = "",
        body: str = "",
        head: str = "",
        base: str = "",
    ) -> None:
        self.number = number
        self.html_url = html_url
        self.title = title
        self.body = body
        self.head = head
        self.base = base
        self.merge_commit_sha: str | None = None

    def merge(self) -> FakeMergeResult:
        self.merge_commit_sha = f"merged-sha-{self.number:04d}"
        return FakeMergeResult(merged=True)


class FakeWorkflow:
    def __init__(self) -> None:
        self.dispatches: list[dict[str, Any]] = []

    def create_dispatch(self, ref: str, inputs: dict[str, str]) -> bool:
        self.dispatches.append({"ref": ref, "inputs": inputs})
        return True


class FakeRepo:
    """Stands in for a PyGithub `Repository` — implements just the surface
    `GitHubClient`'s PR/workflow methods need (the `RepoHandle` protocol),
    so PR creation/merge/workflow-dispatch are testable without a real
    GitHub App credential or network call."""

    def __init__(self) -> None:
        self.created_pulls: list[FakePyGithubPullRequest] = []
        self.workflow = FakeWorkflow()
        self._pulls_by_number: dict[int, FakePyGithubPullRequest] = {}
        self._next_number = 101

    def create_pull(
        self, *, title: str, body: str, head: str, base: str
    ) -> FakePyGithubPullRequest:
        pr = FakePyGithubPullRequest(
            number=self._next_number,
            html_url=f"https://github.com/example/repo/pull/{self._next_number}",
            title=title,
            body=body,
            head=head,
            base=base,
        )
        self._next_number += 1
        self.created_pulls.append(pr)
        self._pulls_by_number[pr.number] = pr
        return pr

    def get_pull(self, number: int) -> FakePyGithubPullRequest:
        return self._pulls_by_number[number]

    def get_workflow(self, file_name: str) -> FakeWorkflow:
        return self.workflow


class ScriptedReviewStrategy:
    """Hands out pre-scripted `ReviewDecision`s in order, one per PR raised,
    so a multi-attempt rejection/retry test can script a different decision
    per attempt without a real LLM call."""

    def __init__(self, decisions: list) -> None:
        self._decisions = list(decisions)

    def review(self, incident, fix_proposal):
        return self._decisions.pop(0)


class FakeSandboxReprovisioner:
    """Fake `SandboxReprovisioner` (app/api/callbacks.py) — records requested
    commits and returns a synthetic container ref, so the deployment-result
    callback's code-caused-failure path is testable without a Docker
    daemon."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def provision(self, source_commit: str) -> str:
        self.calls.append(source_commit)
        return f"fake-container-{source_commit}"


class FakeSandboxFactory:
    """Hands out pre-scripted `ScriptedSandboxHandle`s in order, one per fix
    attempt, so a multi-attempt retry test can script a different outcome
    for each attempt."""

    def __init__(self, handles: list[ScriptedSandboxHandle]) -> None:
        self._handles = list(handles)
        self.provisioned: list[Sandbox] = []
        self.torn_down: list[Sandbox] = []

    def provision(self, incident: Incident) -> tuple[Sandbox, ScriptedSandboxHandle]:
        handle = self._handles.pop(0)
        sandbox = Sandbox(
            incident_id=incident.id,
            container_ref=f"fake-{uuid.uuid4().hex[:8]}",
            source_commit="deadbeef",
            status="ready",
        )
        self.provisioned.append(sandbox)
        return sandbox, handle

    def tear_down(self, sandbox: Sandbox) -> None:
        self.torn_down.append(sandbox)
