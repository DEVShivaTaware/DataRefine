"""Isolated-run identity and process-level locking checks."""

import subprocess
import sys
from pathlib import Path

import pytest

from datarefine.pipeline import pipeline_lock
from scripts import benchmark_isolated


def test_isolation_rejects_production_port_and_invalid_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The benchmark cannot select the production port or an arbitrary project."""

    monkeypatch.setattr(benchmark_isolated, "find_docker", lambda: Path("docker"))
    monkeypatch.setattr(benchmark_isolated, "_run", lambda *_: "")
    with pytest.raises(ValueError, match="identity"):
        benchmark_isolated._identity(tmp_path / "workspace", "datarefine", 55000, 5432)
    with pytest.raises(ValueError, match="identity"):
        benchmark_isolated._identity(tmp_path / "workspace", "datarefine-isolated-1234abcd", 5432, 5432)
    benchmark_isolated._identity(tmp_path / "workspace", "datarefine-isolated-1234abcd", 55000, 5432)


def test_os_lock_rejects_another_process(tmp_path: Path) -> None:
    """An independent Python process cannot acquire a held pipeline lock."""

    child = (
        "from pathlib import Path; import sys; "
        "from datarefine.pipeline import pipeline_lock, PipelineLockError; "
        "\ntry:\n with pipeline_lock(Path(sys.argv[1])): pass\n"
        "except PipelineLockError: sys.exit(42)\n"
    )
    with pipeline_lock(tmp_path):
        completed = subprocess.run(
            [sys.executable, "-c", child, str(tmp_path)],
            capture_output=True, text=True, check=False, timeout=15,
        )
        assert completed.returncode == 42
    completed = subprocess.run(
        [sys.executable, "-c", child, str(tmp_path)],
        capture_output=True, text=True, check=False, timeout=15,
    )
    assert completed.returncode == 0
