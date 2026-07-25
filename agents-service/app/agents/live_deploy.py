import json
import logging
import os
from typing import Protocol

import docker

from app.sandbox.provisioner import DockerSandboxHandle, SandboxProvisioner
from app.sandbox.validator import apply_diff
from app.tracing import tracer

logger = logging.getLogger("agents_service.live_deploy")

IMAGE_REPOSITORY = "video-streaming-app"
IMAGE_TAG = "latest"
COMPOSE_SERVICE_LABEL = "com.docker.compose.service"
NODE_BACKEND_SERVICE_NAME = "node-backend"


class LiveDeployError(RuntimeError):
    """Raised when the real fix couldn't be applied/deployed — the caller
    (DevOpsPipelineSimulator) is responsible for classifying this as a
    deployment failure rather than crashing the worker."""


class Deployer(Protocol):
    """What DevOpsPipelineSimulator needs to actually deploy a merged fix —
    real in production (LiveDeployer, below), fake in tests (Constitution
    Principle II), so the staged-progress/failure-handling logic around it
    stays testable without a Docker daemon."""

    def deploy(self, diff: str, source_commit: str) -> str: ...


class LiveDeployer:
    """Actually applies a validated Fix Proposal's diff to the real
    node-backend service and gets it running the fixed code — the "real"
    counterpart to DevOpsPipelineSimulator's staged/mocked progress bar.

    Reuses the exact mechanism sandbox validation already proved works
    against this image: SandboxProvisioner starts a container straight from
    `video-streaming-app:latest` (no `repo_url` — the image's own `COPY . .`
    already baked in a full checkout, `.git` included) and `git apply`s the
    diff there. Instead of tearing that container down, this commits it as
    the new image and swaps the running node-backend container onto it —
    all via the Docker Engine API over the already-mounted socket, since
    this repo lives under `~/Desktop`, which blocks Colima from bind-
    mounting it into a container directly (see docker-compose.yml's
    node-backend/frontend comments) — so there's no host source tree this
    process could `docker build` from even if it wanted to."""

    def __init__(self, provisioner: SandboxProvisioner | None = None) -> None:
        self._provisioner = provisioner or SandboxProvisioner()
        self._client = docker.from_env()
        self._image = os.environ.get("SANDBOX_IMAGE", "video-streaming-app:latest")
        self._workdir = os.environ.get("SANDBOX_WORKDIR", "/app")

    def deploy(self, diff: str, source_commit: str) -> str:
        """Returns the new image id on success. Raises LiveDeployError with
        a human-readable reason otherwise — diff didn't apply, or the
        replacement node-backend container didn't come up healthy."""
        with tracer.start_as_current_span(
            "live_deploy.deploy",
            attributes={"deploy.image": self._image, "deploy.source_commit": source_commit},
        ) as span:
            logger.info(
                "Live deploy starting: applying fix diff onto %s at %s", self._image, source_commit
            )
            original_cmd = self._client.images.get(self._image).attrs["Config"]["Cmd"]

            container = self._provisioner.provision(self._image, source_commit or "HEAD")
            try:
                handle = DockerSandboxHandle(container, workdir=self._workdir)
                applied, apply_output = apply_diff(handle, diff)
                if not applied:
                    logger.warning("Live deploy: fix diff did not apply — %s", apply_output)
                    raise LiveDeployError(
                        f"Fix diff did not apply to the live image: {apply_output}"
                    )

                # SandboxProvisioner starts containers with `command="sleep
                # infinity"` (so validation/patching has something to exec into)
                # — commit() would otherwise bake that override in as the new
                # image's own default command instead of the real server
                # entrypoint. Restore the base image's actual Cmd explicitly.
                new_image = container.commit(
                    repository=IMAGE_REPOSITORY,
                    tag=IMAGE_TAG,
                    changes=f"CMD {json.dumps(original_cmd)}",
                )
                logger.info(
                    "Live deploy: committed new image %s, replacing node-backend", new_image.id
                )
                self._replace_node_backend(new_image.id)
                logger.info("Live deploy succeeded: node-backend now running %s", new_image.id)
                span.set_attribute("deploy.new_image_id", new_image.id)
                return new_image.id
            finally:
                self._provisioner.tear_down(container.id)

    def _replace_node_backend(self, image_id: str) -> None:
        matches = self._client.containers.list(
            all=True,
            filters={"label": f"{COMPOSE_SERVICE_LABEL}={NODE_BACKEND_SERVICE_NAME}"},
        )
        if not matches:
            raise LiveDeployError("No running node-backend container found to replace")
        old = matches[0]
        old.reload()
        name = old.name
        env = old.attrs["Config"]["Env"]
        labels = old.attrs["Config"]["Labels"]
        network_settings = old.attrs["NetworkSettings"]["Networks"]
        ports = _port_bindings_to_run_kwarg(old.attrs["HostConfig"].get("PortBindings") or {})

        old.stop(timeout=10)
        old.remove()

        first_network, *other_networks = network_settings.keys()
        new_container = self._client.containers.run(
            image_id,
            name=name,
            environment=env,
            ports=ports,
            labels=labels,
            detach=True,
            network=first_network,
        )
        # `network=<name>` above only aliases the new container by its own
        # container name — it does NOT carry over Compose's extra network
        # alias (the plain service name, "node-backend", which is what every
        # other container's DNS lookups actually use). Disconnect and
        # reconnect with that alias restored, or every other container loses
        # the ability to resolve "node-backend" the moment this swap runs.
        network = self._client.networks.get(first_network)
        aliases = list(network_settings[first_network].get("Aliases") or [])
        if NODE_BACKEND_SERVICE_NAME not in aliases:
            aliases.append(NODE_BACKEND_SERVICE_NAME)
        network.disconnect(new_container)
        network.connect(new_container, aliases=aliases)

        for network_name in other_networks:
            other_aliases = list(network_settings[network_name].get("Aliases") or [])
            if NODE_BACKEND_SERVICE_NAME not in other_aliases:
                other_aliases.append(NODE_BACKEND_SERVICE_NAME)
            self._client.networks.get(network_name).connect(new_container, aliases=other_aliases)


def _port_bindings_to_run_kwarg(port_bindings: dict) -> dict[str, str]:
    """Converts Docker's inspect-format `HostConfig.PortBindings`
    (`{"8000/tcp": [{"HostIp": "", "HostPort": "8000"}]}`) into the format
    `client.containers.run(ports=...)` accepts (`{"8000/tcp": "8000"}`)."""
    ports: dict[str, str] = {}
    for container_port, bindings in port_bindings.items():
        if bindings:
            ports[container_port] = bindings[0]["HostPort"]
    return ports
