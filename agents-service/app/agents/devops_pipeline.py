import asyncio
import logging
import os
from datetime import UTC, datetime

import httpx
from sqlalchemy.orm import Session

from app.agents.live_deploy import Deployer, LiveDeployError
from app.agents.watchdog import classify_failure
from app.models.deployment import Deployment
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.orchestration import incident_workflow
from app.tracing import tracer

logger = logging.getLogger("agents_service.devops_pipeline")

# Mirrors deploy-dev.yml / watchdog.py's known step names (research.md §6) so
# this reads as the same pipeline. checkout/install_dependencies/run_tests/
# provision_environment are staged for a live, presenter-friendly progress
# bar — there's no real CI target for those yet (contracts/aws-infra.md/
# infra/ is a separate, not-yet-built phase). deploy_to_dev and health_check
# are real: deploy_to_dev actually applies the merged fix to the live
# node-backend service via `deployer` (LiveDeployer in production), and
# health_check makes a real HTTP request to confirm it came back up.
PIPELINE_STAGES = [
    ("checkout", "Checkout code"),
    ("install_dependencies", "Install dependencies"),
    ("run_tests", "Run tests"),
    ("provision_environment", "Provision environment"),
    ("deploy_to_dev", "Deploy to dev"),
    ("health_check", "Health check"),
]
SIMULATED_STAGES = frozenset(
    {"checkout", "install_dependencies", "run_tests", "provision_environment"}
)
HEALTH_CHECK_URL = os.environ.get("NODE_BACKEND_HEALTH_URL", "http://node-backend:8000/")
HEALTH_CHECK_ATTEMPTS = 10
HEALTH_CHECK_INTERVAL_SECONDS = 1.5


class DevOpsPipelineSimulator:
    """DevOps/CI pipeline behind the "Trigger build" button (see class
    docstring on PIPELINE_STAGES above for what's real vs. staged).
    Progresses `Deployment.pipeline_stages` through `PIPELINE_STAGES` one at
    a time, committing after every status change so a polling UI sees it
    running live, then either marks the deployment succeeded and resolves
    the incident (FR-018), or — on a real deploy_to_dev/health_check
    failure — marks it failed, classifies the failure, and reopens the
    incident (mirrors app/api/callbacks.py's deployment_result handling for
    a real CI-triggered failure)."""

    def __init__(self, session: Session, deployer: Deployer, stage_seconds: float = 1.5) -> None:
        self._session = session
        self._deployer = deployer
        self._stage_seconds = stage_seconds

    async def run(self, incident: Incident, deployment: Deployment) -> None:
        with tracer.start_as_current_span(
            "devops_pipeline.run",
            attributes={"incident.id": str(incident.id), "deployment.id": str(deployment.id)},
        ) as span:
            logger.info(
                "DevOps pipeline starting for incident %s (deployment %s)",
                incident.id,
                deployment.id,
            )
            stages = [
                {
                    "name": name,
                    "label": label,
                    "status": "pending",
                    "started_at": None,
                    "completed_at": None,
                }
                for name, label in PIPELINE_STAGES
            ]
            deployment.pipeline_stages = [dict(stage) for stage in stages]
            self._session.commit()

            diff, source_commit = self._fix_context(deployment)

            for index, (name, _label) in enumerate(PIPELINE_STAGES):
                self._mark(stages, index, "running", deployment)

                if name == "deploy_to_dev":
                    try:
                        self._deployer.deploy(diff, source_commit)
                    except LiveDeployError as exc:
                        span.record_exception(exc, escaped=False)
                        logger.exception("Live deploy failed for incident %s", incident.id)
                        self._mark(stages, index, "failed", deployment)
                        self._fail(incident, deployment, name, str(exc))
                        return
                elif name == "health_check":
                    healthy, detail = await self._check_health()
                    if not healthy:
                        span.add_event("devops_pipeline.health_check_failed", {"detail": detail})
                        logger.warning(
                            "Post-deploy health check failed for incident %s: %s",
                            incident.id,
                            detail,
                        )
                        self._mark(stages, index, "failed", deployment)
                        self._fail(incident, deployment, name, detail)
                        return
                elif name in SIMULATED_STAGES:
                    await asyncio.sleep(self._stage_seconds)

                self._mark(stages, index, "succeeded", deployment)

            deployment.status = "succeeded"
            deployment.completed_at = datetime.now(UTC)
            incident_workflow.transition(incident, "resolved")
            self._session.commit()
            logger.info(
                "DevOps pipeline succeeded for incident %s (deployment %s)",
                incident.id,
                deployment.id,
            )

    def _fix_context(self, deployment: Deployment) -> tuple[str, str]:
        pull_request = self._session.get(PullRequest, deployment.pull_request_id)
        fix_proposal = self._session.get(FixProposal, pull_request.fix_proposal_id)
        return fix_proposal.diff, deployment.source_commit or "HEAD"

    def _mark(self, stages: list[dict], index: int, status: str, deployment: Deployment) -> None:
        # Rebuild every dict fresh rather than mutating in place: mutating
        # the dict already referenced by the previously-assigned
        # pipeline_stages list means SQLAlchemy's change-detection (which
        # compares the new value against the last-committed one) sees no
        # difference and silently skips the UPDATE — the JSON column never
        # leaves its initial state even though other columns do update.
        now = datetime.now(UTC).isoformat()
        stage = dict(stages[index])
        stage["status"] = status
        if status == "running":
            stage["started_at"] = now
        elif status in ("succeeded", "failed"):
            stage["completed_at"] = now
        stages[index] = stage
        deployment.pipeline_stages = [dict(s) for s in stages]
        self._session.commit()

    def _fail(
        self, incident: Incident, deployment: Deployment, failed_step: str, detail: str
    ) -> None:
        deployment.status = "failed"
        deployment.completed_at = datetime.now(UTC)
        deployment.failure_classification = classify_failure(failed_step)
        # Both real failure modes here (diff didn't apply / service didn't
        # come back up) are config/environment-class, not code-class — the
        # diff already passed rigorous sandbox validation before ever
        # reaching this point, so reopening at fix_proposed (not analyzing)
        # matches app/api/callbacks.py's config_caused branch.
        incident_workflow.transition(incident, "fix_proposed")
        self._session.commit()

    async def _check_health(self) -> tuple[bool, str]:
        last_error = ""
        for _ in range(HEALTH_CHECK_ATTEMPTS):
            try:
                response = await asyncio.to_thread(httpx.get, HEALTH_CHECK_URL, timeout=5.0)
                # Any real HTTP response (even a 404 — node-backend only
                # mounts /api/v1/*) proves the process is up and serving;
                # only a connection failure means it didn't come back.
                return True, f"responded with {response.status_code}"
            except httpx.HTTPError as exc:
                last_error = str(exc)
                await asyncio.sleep(HEALTH_CHECK_INTERVAL_SECONDS)
        return False, f"node-backend did not come back up: {last_error}"
