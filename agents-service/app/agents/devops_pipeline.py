import asyncio
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.deployment import Deployment
from app.models.incident import Incident
from app.orchestration import incident_workflow

# Mirrors deploy-dev.yml / watchdog.py's known step names (research.md §6) so
# this reads as the same pipeline, just run as a live, presenter-friendly
# simulation instead of a real GitHub Actions job — there's no real CI
# target for this repo yet (contracts/aws-infra.md / infra/ is a separate,
# not-yet-built phase). This is the demo-scope "CloudBees-style" build
# pipeline the PR-approval flow kicks off once a human approves in the
# review UI (app/api/pull_requests.py).
PIPELINE_STAGES = [
    ("checkout", "Checkout code"),
    ("install_dependencies", "Install dependencies"),
    ("run_tests", "Run tests"),
    ("provision_environment", "Provision environment"),
    ("deploy_to_dev", "Deploy to dev"),
    ("health_check", "Health check"),
]


class DevOpsPipelineSimulator:
    """Mocked DevOps/CI pipeline: progresses `Deployment.pipeline_stages`
    through `PIPELINE_STAGES` one at a time, committing after every status
    change so a polling UI sees it running live, then marks the deployment
    succeeded and resolves the incident (FR-018)."""

    def __init__(self, session: Session, stage_seconds: float = 1.5) -> None:
        self._session = session
        self._stage_seconds = stage_seconds

    async def run(self, incident: Incident, deployment: Deployment) -> None:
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

        for index, stage in enumerate(stages):
            # Rebuild every dict fresh rather than mutating `stage` in
            # place: mutating in place changes the same dict object the
            # previously-assigned `pipeline_stages` list already holds, so
            # SQLAlchemy's change-detection (which compares the new value
            # against the last-committed one) sees no difference and
            # silently skips the UPDATE — the JSON column never leaves its
            # initial "pending" state even though `status`/`completed_at`
            # on the row do update correctly.
            stage = {**stage, "status": "running", "started_at": datetime.now(UTC).isoformat()}
            stages[index] = stage
            deployment.pipeline_stages = [dict(s) for s in stages]
            self._session.commit()

            await asyncio.sleep(self._stage_seconds)

            stage = {**stage, "status": "succeeded", "completed_at": datetime.now(UTC).isoformat()}
            stages[index] = stage
            deployment.pipeline_stages = [dict(s) for s in stages]
            self._session.commit()

        deployment.status = "succeeded"
        deployment.completed_at = datetime.now(UTC)
        incident_workflow.transition(incident, "resolved")
        self._session.commit()
