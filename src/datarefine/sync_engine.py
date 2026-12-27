"""Run the standard eleven-stage pipeline in an owned retail generation."""

import json
import os
import re
import socket
import subprocess
from collections.abc import Callable
from pathlib import Path
from threading import Event

from dotenv import dotenv_values

from datarefine.acquisition import CSV_NAME, WORKBOOK_NAME, sha256_file
from datarefine.config import PROJECT_ROOT, load_database_settings, load_settings
from datarefine.database.docker import _run, find_docker
from datarefine.isolated import copy_project
from datarefine.pipeline import utc_now
from datarefine.pipeline_events import LIMIT, Decoder
from datarefine.pipeline_publication import checked
from datarefine.pipeline_state import validate_stage
from datarefine.runtime import FROZEN, command
from datarefine.validation import EXPECTED_COLUMNS


def require(value: object) -> None:
    """Reject invalid identity without printing private values."""
    if not value:
        raise ValueError("Invalid synchronization evidence")


def resource(key: str) -> str:
    """Never select production Docker resources."""
    require(re.fullmatch("[a-f0-9]{32}", key))
    return "datarefine-isolated-" + key[:8]


def provision(folder: Path, digest: str, count: int, hmac_key: str) -> None:
    """Allocate a new isolated Compose identity before any database access."""
    project = resource(folder.name)
    docker = find_docker()
    require(
        not _run(
            docker,
            [
                "ps",
                "-a",
                "--filter",
                f"label=com.docker.compose.project={project}",
                "--format",
                "{{.Names}}",
            ],
            PROJECT_ROOT,
        )
    )
    require(
        not _run(
            docker,
            ["volume", "ls", "-q", "--filter", "name=" + project + "_postgres_data"],
            PROJECT_ROOT,
        )
    )
    require(
        not _run(
            docker,
            ["network", "ls", "-q", "--filter", "name=" + project + "_private"],
            PROJECT_ROOT,
        )
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    require(port != load_database_settings().port)
    source = validate_stage("acquisition", load_settings())
    require(re.fullmatch("[a-f0-9]{64}", hmac_key))
    copy_project(folder, project, port, hmac_key)
    (folder / "owned").write_bytes(project.encode())
    path = folder / "data/raw" / CSV_NAME
    (folder / "capture.csv").rename(path)
    require(
        sha256_file(path) == digest
        and sha256_file(folder / "data/raw" / WORKBOOK_NAME)
        == source["original_sha256"]
    )
    meta = {
        k: source[k]
        for k in (
            "dataset_name",
            "official_source_url",
            "license",
            "original_filename",
            "original_file_size_bytes",
            "original_sha256",
        )
    }
    meta.update(
        acquisition_method="monitored_snapshot",
        acquisition_timestamp=utc_now(),
        conversion_status="not_applicable",
        generation=folder.name,
        generated_csv_filename=CSV_NAME,
        generated_csv_file_size_bytes=path.stat().st_size,
        generated_csv_sha256=digest,
        combined_record_count=count,
        column_names=EXPECTED_COLUMNS,
        reference_csv=source["generated_csv_sha256"],
    )
    (folder / "reports/quality/dataset_metadata.json").write_text(
        json.dumps(meta), encoding="utf8"
    )


def environment(folder: Path, digest: str) -> dict:
    """Strip inherited database, Docker and interpreter overrides."""
    project = resource(folder.name)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(
            (
                "DB_",
                "DATAREFINE_",
                "POSTGRES_",
                "PYTHON",
                "COMPOSE_",
                "PG",
                "CUSTOMER_HMAC",
                "DOCKER_",
            )
        )
    }
    cfg = dotenv_values(checked(folder, ".env"), interpolate=False)
    require(
        cfg["DATAREFINE_COMPOSE_PROJECT"] == project
        and cfg["DATAREFINE_POSTGRES_CONTAINER"] == project + "-postgres"
        and cfg["DATAREFINE_ISOLATED_RUN"] == "1"
        and cfg["POSTGRES_HOST"] == "127.0.0.1"
        and int(cfg["POSTGRES_PORT"]) != load_database_settings().port
    )
    if FROZEN:
        env["DATAREFINE_WORKSPACE"] = str(folder)
    env.update(PYTHONPATH=str(folder / "src"), DATAREFINE_CAPTURE_SHA256=digest)
    return env


class Control:
    """Relay cancellation only through the existing stage-boundary protocol."""

    def __init__(self) -> None:
        self.stop = Event()
        self.process = None

    def cancel(self) -> None:
        """Do not kill a transaction or a subprocess."""
        self.stop.set()
        p = self.process
        if p and p.poll() is None:
            try:
                p.stdin.write(b"C")
                p.stdin.flush()
            except (ValueError, OSError):
                return

    def check(self) -> None:
        """Stop before the next operation."""
        if self.stop.is_set():
            raise InterruptedError

    def execute(self, folder: Path, digest: str, notify: Callable) -> None:
        """Discard all output except validated engine events."""
        decoder = Decoder("run")
        event = {}
        self.check()
        with subprocess.Popen(
            command("run", "--events"),
            cwd=folder,
            env=environment(folder, digest),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as p:
            self.process = p
            if self.stop.is_set():
                self.cancel()
            try:
                while line := p.stdout.readline(LIMIT + 2):
                    event = decoder.accept(line.strip())
                    if event["kind"] == "stage":
                        notify(event["key"], event["state"])
                code = p.wait()
            finally:
                self.process = None
        self.check()
        require(
            code == 0
            and decoder.done
            and event["kind"] == "end"
            and event["state"] == "completed"
        )
