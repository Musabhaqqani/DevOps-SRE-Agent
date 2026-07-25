import io
import os
import tarfile
import uuid

import docker
from docker.models.containers import Container

from app.tracing import tracer

WORKDIR = "/workspace"


class SandboxProvisioner:
    """Provisions and tears down ephemeral sandbox containers for fix
    validation (FR-004). Reads `SANDBOX_EXECUTION_TARGET`/`DOCKER_HOST` per
    contracts/aws-infra.md; the same `docker.from_env()` client works
    unmodified against the mounted local socket (Compose) and the EC2 sandbox
    pool's own daemon (AWS) — no environment-specific branching."""

    def __init__(self) -> None:
        self._execution_target = os.environ.get("SANDBOX_EXECUTION_TARGET", "local")
        self._client = docker.from_env()

    def provision(self, image: str, source_commit: str, repo_url: str | None = None) -> Container:
        """Starts a sandbox container and, when `repo_url` is given, checks it
        out at `source_commit` — the incident's source commit — into
        `WORKDIR` (FR-004) before any fix attempt is applied."""
        with tracer.start_as_current_span(
            "sandbox.provision",
            attributes={"sandbox.image": image, "sandbox.source_commit": source_commit},
        ):
            name = f"sandbox-{source_commit[:12]}-{uuid.uuid4().hex[:8]}"
            container = self._client.containers.run(
                image, name=name, detach=True, command="sleep infinity"
            )
            if repo_url:
                self._checkout(container, repo_url, source_commit)
            return container

    def _checkout(self, container: Container, repo_url: str, source_commit: str) -> None:
        exit_code, output = container.exec_run(f"git clone {repo_url} {WORKDIR}")
        if exit_code != 0:
            raise RuntimeError(f"Failed to clone {repo_url} into sandbox: {output}")
        exit_code, output = container.exec_run(f"git -C {WORKDIR} checkout {source_commit}")
        if exit_code != 0:
            raise RuntimeError(f"Failed to checkout {source_commit} in sandbox: {output}")

    def tear_down(self, container_id: str) -> None:
        with tracer.start_as_current_span(
            "sandbox.tear_down", attributes={"sandbox.container_id": container_id}
        ):
            container = self._client.containers.get(container_id)
            container.remove(force=True)


class DockerSandboxHandle:
    """Adapts a real Docker SDK `Container` to the `SandboxHandle` protocol
    `sandbox/validator.py` operates against, so validation logic stays
    testable without a Docker daemon (Constitution Principle II) while
    production runs it against the genuine sandbox container."""

    def __init__(self, container: Container, workdir: str = WORKDIR) -> None:
        self._container = container
        self._workdir = workdir

    def write_file(self, path: str, content: str) -> None:
        tar_stream = io.BytesIO()
        data = content.encode()
        with tarfile.open(fileobj=tar_stream, mode="w") as tar:
            info = tarfile.TarInfo(name=path)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        tar_stream.seek(0)
        self._container.put_archive(self._workdir, tar_stream)

    def run(self, command: str) -> tuple[int, str]:
        exit_code, output = self._container.exec_run(f"sh -c 'cd {self._workdir} && {command}'")
        text = output.decode() if isinstance(output, bytes) else str(output)
        return exit_code, text
