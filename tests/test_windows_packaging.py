"""Packaging-only regressions for trusted paths and worker dispatch."""

import sys
from pathlib import Path

import pytest

from datarefine import runtime


def test_source_command() -> None:
    """The Python CLI must retain its own interpreter flags."""
    assert runtime.workspace() == Path(__file__).resolve().parents[1]
    assert runtime.command("status") == [
        sys.executable, "-P", "-s", "-u", "-m", "datarefine", "status"
    ]


def test_packaged_storage(tmp_path, monkeypatch) -> None:
    """Use a profile workspace independent of the launch directory."""
    monkeypatch.setattr(runtime, "FROZEN", True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("DATAREFINE_WORKSPACE", raising=False)
    monkeypatch.chdir(tmp_path)
    root = runtime.workspace()
    assert root == tmp_path / "DataRefine/LocalBuild/workspace"
    assert (root / "logs").is_dir()
    assert not (root / ".env").exists()
    target = tmp_path / "project with spaces"
    target.mkdir()
    pointer = runtime.user_home() / "workspace.txt"
    pointer.write_text(str(target), encoding="utf8")
    assert runtime.workspace() == target
    monkeypatch.setenv("DATAREFINE_WORKSPACE", str(root))
    assert runtime.workspace() == root
    assert runtime.command("status", "--events") == [
        str(Path(sys.executable).with_name("DataRefineCLI.exe")), "status", "--events"
    ]


@pytest.mark.parametrize("bad", ["relative", "../outside", r"\\host\share\folder"])
def test_untrusted_workspace(tmp_path, monkeypatch, bad) -> None:
    """Reject relative and network workspace overrides."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(runtime, "FROZEN", True)
    monkeypatch.setenv("DATAREFINE_WORKSPACE", bad)
    with pytest.raises(ValueError):
        runtime.workspace()
