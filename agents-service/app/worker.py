import asyncio
import logging
import os
import uuid
from pathlib import Path

import networkx as nx
import redis.asyncio as redis

from app.agents.fixer import FixerOrchestrator, GeminiFixGenerator
from app.agents.rca.context_agent import ContextAgent
from app.agents.rca.dependency_agent import DependencyAgent
from app.agents.rca.log_agent import LogAgent
from app.agents.reviewer import ReviewerAgent
from app.agents.watchdog import WatchDogAgent
from app.integrations.db import get_session_factory
from app.integrations.github_client import GitHubClient
from app.integrations.signoz_client import SignozClient
from app.knowledge_base.graphify_client import GraphifyClient
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.incident import Incident
from app.models.sandbox import Sandbox
from app.orchestration.event_bus import EventBus
from app.orchestration.incident_cycle import IncidentCycle
from app.orchestration.review_cycle import ReviewCycle
from app.sandbox.provisioner import DockerSandboxHandle, SandboxProvisioner
from app.sandbox.validator import SandboxValidator

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("agents_worker")

CONSUMER_GROUP = "agents-workers"
SANDBOX_IMAGE = os.environ.get("SANDBOX_IMAGE", "video-streaming-app-sandbox:latest")
SANDBOX_WORKDIR = os.environ.get("SANDBOX_WORKDIR", "/app")
# No real commit tracking exists yet for a freshly-detected incident (SigNoz
# alerts don't carry one — contracts/signoz-webhook.md) and no `repo_url` is
# passed to `provision()` here, so nothing actually checks this out inside
# the sandbox; it only labels the Sandbox row. Real commit tracking is a
# later-phase concern.
SOURCE_COMMIT_PLACEHOLDER = os.environ.get("INCIDENT_SOURCE_COMMIT", "HEAD")


class LiveSandboxFactory:
    """Adapts the Docker-backed `SandboxProvisioner` (sandbox/provisioner.py)
    to the `SandboxFactory` protocol `IncidentCycle` expects — the real
    counterpart to the test suite's `FakeSandboxFactory`."""

    def __init__(self, provisioner: SandboxProvisioner, source_commit: str) -> None:
        self._provisioner = provisioner
        self._source_commit = source_commit

    def provision(self, incident: Incident) -> tuple[Sandbox, DockerSandboxHandle]:
        container = self._provisioner.provision(SANDBOX_IMAGE, self._source_commit)
        sandbox = Sandbox(
            incident_id=incident.id,
            container_ref=container.id,
            source_commit=self._source_commit,
            status="ready",
        )
        return sandbox, DockerSandboxHandle(container, workdir=SANDBOX_WORKDIR)

    def tear_down(self, sandbox: Sandbox) -> None:
        self._provisioner.tear_down(sandbox.container_ref)


def _load_graphify(checkout_path: Path) -> GraphifyClient:
    client = GraphifyClient(checkout_path)
    if not checkout_path.exists():
        logger.warning(
            "Video-Streaming-App checkout not found at %s — Context/Dependency "
            "Agent evidence will be empty for this run",
            checkout_path,
        )
        client._graph = nx.DiGraph()  # noqa: SLF001 - no checkout to load; fall back to empty
        return client

    logger.info("Loading Graphify graph from %s ...", checkout_path)
    try:
        client.load()
        logger.info("Graphify graph loaded")
    except Exception:
        logger.exception("Graphify load failed — continuing with an empty graph")
        client._graph = nx.DiGraph()  # noqa: SLF001
    return client


def _build_fix_generator() -> GeminiFixGenerator | None:
    """Only built when `GEMINI_API_KEY` is configured — without it,
    `FixerOrchestrator` falls back to its own `HeuristicFixGenerator`
    default, so RCA still runs and produces a (placeholder) Fix Proposal."""
    if not os.environ.get("GEMINI_API_KEY"):
        logger.info("GEMINI_API_KEY not set — fix proposals will use the heuristic placeholder")
        return None
    return GeminiFixGenerator()


def _build_review_and_watchdog(session) -> tuple[ReviewCycle | None, WatchDogAgent | None]:
    """Builds the PR/review/deploy step against a real GitHub repo when a
    GitHub App is configured; otherwise, unless explicitly disabled via
    `USE_FAKE_GITHUB=false`, falls back to an in-process fake repo
    (`scripts/local_fake_repo.py`) so `ReviewCycle`/`ReviewerAgent`/
    `WatchDogAgent` still run for real — genuine approve/reject logic, KB
    write, state transitions — with only the GitHub transport faked. This is
    a local/manual-testing convenience only; it never runs in production
    (GitHub App config is always present there)."""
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
        session,
        github_client,
        repo,
        ReviewerAgent(),
        IncidentHistoryRepository(session),
        base_branch,
    )
    watchdog = WatchDogAgent(session, github_client, repo, ref=base_branch)
    return review_cycle, watchdog


async def _handle_event(event: dict, session_factory, graphify_client: GraphifyClient) -> None:
    if event["event_type"] != "incident_created":
        return

    incident_id = uuid.UUID(event["payload"]["incident_id"])
    session = session_factory()
    try:
        incident = session.get(Incident, incident_id)
        if incident is None:
            logger.warning("incident_created event for unknown incident %s", incident_id)
            return

        fixer = FixerOrchestrator(
            log_agent=LogAgent(SignozClient()),
            context_agent=ContextAgent(graphify_client),
            dependency_agent=DependencyAgent(graphify_client),
            incident_history=IncidentHistoryRepository(session),
            fix_generator=_build_fix_generator(),
        )
        sandbox_factory = LiveSandboxFactory(SandboxProvisioner(), SOURCE_COMMIT_PLACEHOLDER)
        review_cycle, watchdog = _build_review_and_watchdog(session)
        cycle = IncidentCycle(
            session,
            fixer,
            SandboxValidator(),
            sandbox_factory,
            review_cycle=review_cycle,
            watchdog=watchdog,
        )

        logger.info("Running incident cycle for %s (%s)", incident.id, incident.service)
        cycle.run(incident)
        session.commit()
        logger.info("Incident %s finished at status=%s", incident.id, incident.status)
    except Exception:
        session.rollback()
        logger.exception("Failed to process incident_created event for incident %s", incident_id)
    finally:
        session.close()


async def main() -> None:
    checkout_path = Path(
        os.environ.get("VIDEO_STREAMING_APP_CHECKOUT_PATH", "/video-streaming-app")
    )
    graphify_client = _load_graphify(checkout_path)

    # socket_timeout MUST exceed the BLOCK duration passed to read() below —
    # redis-py's client-side socket timeout races the server-side BLOCK
    # otherwise, and the client raises TimeoutError before Redis ever gets a
    # chance to respond with "no message yet".
    read_block_ms = 5000
    redis_client = redis.from_url(
        os.environ["REDIS_URL"], socket_timeout=(read_block_ms / 1000) + 5
    )
    event_bus = EventBus(redis_client)
    session_factory = get_session_factory()
    consumer_name = f"worker-{uuid.uuid4().hex[:8]}"

    logger.info("agents-worker started, consumer=%s", consumer_name)
    try:
        while True:
            events = await event_bus.read(
                CONSUMER_GROUP, consumer_name, count=1, block_ms=read_block_ms
            )
            for message_id, event in events:
                await _handle_event(event, session_factory, graphify_client)
                await event_bus.ack(CONSUMER_GROUP, message_id)
    finally:
        await redis_client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
