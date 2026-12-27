"""Docker Desktop discovery and guarded Compose execution on Windows."""

import json
import os
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path


class DockerError(RuntimeError):
    """A Docker failure without configuration values or credentials."""


def compose_identity() -> tuple[str, str]:
    """Allow a strictly named isolated service while preserving production defaults."""

    project = os.getenv("DATAREFINE_COMPOSE_PROJECT", "datarefine")
    container = os.getenv("DATAREFINE_POSTGRES_CONTAINER", "datarefine-postgres")
    if (project, container) == ("datarefine", "datarefine-postgres"):
        return project, container
    marker = os.getenv("DATAREFINE_ISOLATED_RUN")
    if (marker != "1" or not re.fullmatch(r"datarefine-isolated-[a-f0-9]{8}", project)
            or container != f"{project}-postgres"):
        raise DockerError("Isolated Compose identity is invalid")
    return project, container


def find_docker() -> Path:
    """Locate Docker on PATH or in the normal per-user Docker Desktop install."""

    command = shutil.which("docker")
    if command:
        return Path(command)
    local = os.getenv("LOCALAPPDATA")
    if local:
        path = Path(local) / "Programs" / "DockerDesktop" / "resources" / "bin" / "docker.exe"
        if path.is_file():
            return path
    raise DockerError("Docker CLI is unavailable")


def _run(docker: Path, args: list[str], root: Path, timeout: int = 120) -> str:
    environment = os.environ.copy()
    environment["PATH"] = str(docker.parent) + os.pathsep + environment.get("PATH", "")
    try:
        result = subprocess.run(
            [str(docker), *args], cwd=root, capture_output=True, text=True,
            timeout=timeout, check=False, env=environment,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise DockerError("Docker command could not complete") from None
    if result.returncode:
        raise DockerError("Docker command failed")
    return result.stdout.strip()


def verify_docker(docker: Path, root: Path) -> tuple[str, str]:
    """Verify Compose and a reachable Linux container engine."""

    version = _run(docker, ["--version"], root)
    compose = _run(docker, ["compose", "version"], root)
    if _run(docker, ["info", "--format", "{{.OSType}}"], root) != "linux":
        raise DockerError("Docker is not using Linux containers")
    return version, compose


def start_postgres(docker: Path, root: Path) -> None:
    """Start only the DataRefine Compose service, preserving existing volumes."""

    compose_identity()
    _run(docker, ["compose", "--env-file", ".env", "-f", "compose.yaml", "config", "--quiet"], root)
    _run(
        docker, ["compose", "--env-file", ".env", "-f", "compose.yaml", "up", "-d", "postgres"],
        root, timeout=600,
    )


def wait_for_health(docker: Path, root: Path, timeout_seconds: int = 180) -> None:
    """Wait for the PostgreSQL service's Docker health check to pass."""

    _, container = compose_identity()
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        status = _run(docker, ["inspect", "--format", "{{.State.Health.Status}}", container], root)
        if status == "healthy":
            return
        if status == "unhealthy":
            raise DockerError("PostgreSQL container is unhealthy")
        time.sleep(3)
    raise DockerError("PostgreSQL health check timed out")


def verify_port(docker: Path, root: Path, port: int) -> None:
    """Reject a host-port conflict unless the existing service is this project."""

    _, container = compose_identity()
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", port))
            return
        except OSError:
            pass
    names = _run(docker, ["ps", "--format", "{{.Names}}"], root).splitlines()
    if container not in names:
        raise DockerError("Configured localhost PostgreSQL port is already in use")


def verify_binding(docker: Path, root: Path, port: int) -> None:
    """Verify Compose ownership and a localhost-only published database port."""

    expected_project, container = compose_identity()
    project = _run(
        docker,
        ["inspect", "--format", '{{index .Config.Labels "com.docker.compose.project"}}', container],
        root,
    )
    if project != expected_project:
        raise DockerError("PostgreSQL container is not owned by this Compose project")
    ports = json.loads(_run(
        docker, ["inspect", "--format", "{{json .NetworkSettings.Ports}}", container], root,
    ))
    bindings = ports.get("5432/tcp")
    if not bindings or len(bindings) != 1 or bindings[0] != {"HostIp": "127.0.0.1", "HostPort": str(port)}:
        raise DockerError("PostgreSQL port is not bound only to localhost")
