import logging

from sqlalchemy.orm import Session

from app.integrations.github_client import GitHubClient, RepoHandle
from app.models.deployment import Deployment
from app.models.incident import Incident
from app.models.pull_request import PullRequest
from app.tracing import tracer

logger = logging.getLogger("agents_service.watchdog")

DEPLOY_WORKFLOW_FILE = "deploy-dev.yml"

# Mirrors the step `id`s in .github/workflows/deploy-dev.yml (T066) — kept in
# lockstep with that file so failure classification is a cheap, reliable
# lookup against known step identity rather than free-text log parsing
# (research.md §6).
CODE_CAUSED_STEPS = frozenset({"checkout", "install_dependencies", "run_tests"})
# health_check: the real post-deploy HTTP check DevOpsPipelineSimulator runs
# after LiveDeployer swaps node-backend onto the new image — a failure here
# means the deploy "succeeded" but the service didn't come back up, which is
# the same class of problem as deploy_to_dev itself failing.
CONFIG_CAUSED_STEPS = frozenset({"provision_environment", "deploy_to_dev", "health_check"})


class UnknownDeployStepError(ValueError):
    def __init__(self, failed_step: str) -> None:
        super().__init__(f"Unrecognized deploy pipeline step: {failed_step!r}")
        self.failed_step = failed_step


def classify_failure(failed_step: str) -> str:
    """Classifies a deploy-dev.yml failure by which step failed (FR-019,
    FR-020, FR-021): build/test/application-start steps are code-caused;
    environment/secrets/infrastructure-provisioning steps are
    configuration-caused (research.md §6)."""
    with tracer.start_as_current_span(
        "watchdog.classify_failure", attributes={"watchdog.failed_step": failed_step}
    ) as span:
        if failed_step in CODE_CAUSED_STEPS:
            classification = "code_caused"
        elif failed_step in CONFIG_CAUSED_STEPS:
            classification = "config_caused"
        else:
            raise UnknownDeployStepError(failed_step)
        span.set_attribute("watchdog.failure_classification", classification)
        return classification


class WatchDogAgent:
    """DevOps agent: once a fix's PR is approved and merged, triggers the
    dev-deploy pipeline with no manual step (FR-018)."""

    def __init__(
        self, session: Session, github_client: GitHubClient, repo: RepoHandle, ref: str = "main"
    ) -> None:
        self._session = session
        self._github_client = github_client
        self._repo = repo
        self._ref = ref

    def deploy(self, incident: Incident, pull_request: PullRequest) -> Deployment:
        with tracer.start_as_current_span(
            "watchdog.deploy",
            attributes={
                "incident.id": str(incident.id),
                "pull_request.github_pr_number": pull_request.github_pr_number,
            },
        ) as span:
            merged_pr = self._repo.get_pull(pull_request.github_pr_number)
            source_commit = getattr(merged_pr, "merge_commit_sha", None)

            deployment = Deployment(
                pull_request_id=pull_request.id,
                github_actions_run_id="",  # unknown until deploy-dev.yml reports back
                status="running",
                source_commit=source_commit,
            )
            self._session.add(deployment)
            self._session.flush()

            self._github_client.trigger_workflow(
                self._repo,
                DEPLOY_WORKFLOW_FILE,
                self._ref,
                inputs={"deploymentId": str(deployment.id)},
            )
            span.set_attribute("deployment.id", str(deployment.id))
            logger.info(
                "WatchDog triggered %s for incident %s (PR #%s, deployment %s, commit %s)",
                DEPLOY_WORKFLOW_FILE,
                incident.id,
                pull_request.github_pr_number,
                deployment.id,
                source_commit,
            )
            return deployment
