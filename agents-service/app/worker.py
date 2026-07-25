import asyncio
import logging
import os
import uuid
from pathlib import Path

import networkx as nx
import redis.asyncio as redis
from opentelemetry import trace

from app.agents.devops_pipeline import DevOpsPipelineSimulator
from app.agents.fixer import FixerOrchestrator, GeminiFixGenerator
from app.agents.live_deploy import LiveDeployer
from app.agents.rca.context_agent import ContextAgent
from app.agents.rca.dependency_agent import DependencyAgent
from app.agents.rca.log_agent import LogAgent
from app.integrations.db import get_session_factory
from app.integrations.signoz_client import SignozClient
from app.knowledge_base.graphify_client import GraphifyClient
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.deployment import Deployment
from app.models.incident import Incident
from app.models.sandbox import Sandbox
from app.observability import configure_logging
from app.orchestration.event_bus import EventBus
from app.orchestration.incident_cycle import IncidentCycle
from app.orchestration.repo_factory import build_review_and_watchdog
from app.sandbox.provisioner import DockerSandboxHandle, SandboxProvisioner
from app.sandbox.validator import SandboxValidator
from app.tracing import configure_tracing, tracer

configure_logging()
configure_tracing()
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


def _build_incident_cycle(session, graphify_client: GraphifyClient) -> IncidentCycle:
    fixer = FixerOrchestrator(
        log_agent=LogAgent(SignozClient()),
        context_agent=ContextAgent(graphify_client),
        dependency_agent=DependencyAgent(graphify_client),
        incident_history=IncidentHistoryRepository(session),
        fix_generator=_build_fix_generator(),
    )
    sandbox_factory = LiveSandboxFactory(SandboxProvisioner(), SOURCE_COMMIT_PLACEHOLDER)
    review_cycle, _watchdog = build_review_and_watchdog(session)
    return IncidentCycle(
        session, fixer, SandboxValidator(), sandbox_factory, review_cycle=review_cycle
    )


async def _handle_incident_created(payload: dict, session, graphify_client: GraphifyClient) -> None:
    incident_id = uuid.UUID(payload["incident_id"])
    incident = session.get(Incident, incident_id)
    if incident is None:
        logger.warning("incident_created event for unknown incident %s", incident_id)
        return

    cycle = _build_incident_cycle(session, graphify_client)
    logger.info("Running incident cycle for %s (%s)", incident.id, incident.service)
    cycle.run(incident)
    logger.info("Incident %s finished at status=%s", incident.id, incident.status)


async def _handle_pr_rejected(payload: dict, session, graphify_client: GraphifyClient) -> None:
    incident_id = uuid.UUID(payload["incident_id"])
    incident = session.get(Incident, incident_id)
    if incident is None:
        logger.warning("pr_rejected event for unknown incident %s", incident_id)
        return

    cycle = _build_incident_cycle(session, graphify_client)
    logger.info("Retrying incident %s after PR rejection", incident.id)
    cycle.retry_after_rejection(incident, payload["feedback_notes"])
    logger.info("Incident %s now at status=%s", incident.id, incident.status)


async def _handle_build_triggered(payload: dict, session) -> None:
    incident_id = uuid.UUID(payload["incident_id"])
    deployment_id = uuid.UUID(payload["deployment_id"])
    incident = session.get(Incident, incident_id)
    deployment = session.get(Deployment, deployment_id)
    if incident is None or deployment is None:
        logger.warning("build_triggered event for unknown incident/deployment %s", payload)
        return

    logger.info("Running DevOps pipeline for incident %s", incident.id)
    await DevOpsPipelineSimulator(session, deployer=LiveDeployer()).run(incident, deployment)
    logger.info("Incident %s finished at status=%s", incident.id, incident.status)


async def _handle_event(event: dict, session_factory, graphify_client: GraphifyClient) -> None:
    event_type = event["event_type"]
    payload = event["payload"]
    if event_type not in ("incident_created", "pr_rejected", "build_triggered"):
        return

    # Root span for this event: no trace context is propagated across the
    # Redis stream, so each event the worker processes starts a fresh trace
    # here rather than continuing the webhook request's HTTP trace.
    with tracer.start_as_current_span(
        "worker.handle_event",
        attributes={"event.type": event_type, "incident.id": payload.get("incident_id", "")},
    ) as span:
        session = session_factory()
        try:
            if event_type == "incident_created":
                await _handle_incident_created(payload, session, graphify_client)
            elif event_type == "pr_rejected":
                await _handle_pr_rejected(payload, session, graphify_client)
            else:
                await _handle_build_triggered(payload, session)
            session.commit()
        except Exception as exc:
            session.rollback()
            span.record_exception(exc, escaped=False)
            span.set_status(trace.Status(trace.StatusCode.ERROR))
            logger.exception("Failed to process %s event: %s", event_type, payload)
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
