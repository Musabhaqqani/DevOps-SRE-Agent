import os
import uuid

import docker
from docker.models.containers import Container


class SandboxProvisioner:
    """Provisions and tears down ephemeral sandbox containers for fix
    validation (FR-004). Reads `SANDBOX_EXECUTION_TARGET`/`DOCKER_HOST` per
    contracts/aws-infra.md; the same `docker.from_env()` client works
    unmodified against the mounted local socket (Compose) and the EC2 sandbox
    pool's own daemon (AWS) — no environment-specific branching. Provisioning
    and teardown only — applying a fix diff inside the sandbox is a later
    phase."""

    def __init__(self) -> None:
        self._execution_target = os.environ.get("SANDBOX_EXECUTION_TARGET", "local")
        self._client = docker.from_env()

    def provision(self, image: str, source_commit: str) -> Container:
        name = f"sandbox-{source_commit[:12]}-{uuid.uuid4().hex[:8]}"
        return self._client.containers.run(image, name=name, detach=True, command="sleep infinity")

    def tear_down(self, container_id: str) -> None:
        container = self._client.containers.get(container_id)
        container.remove(force=True)
