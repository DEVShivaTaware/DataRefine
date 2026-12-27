"""CLI behavior and exit-code tests."""

import pytest

from datarefine import cli
from datarefine.pipeline import PipelineInputError


def test_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Top-level help advertises the three supported commands."""

    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    output = capsys.readouterr().out
    assert all(command in output for command in ("run", "doctor", "status"))


def test_doctor_exit_codes(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A blocking prerequisite yields a nonzero exit without exposing details."""

    monkeypatch.setattr(cli, "doctor", lambda: [{"name": "HMAC configuration", "status": "blocked", "detail": "secret-value"}])
    assert cli.main(["doctor"]) == 1
    assert "secret-value" not in capsys.readouterr().out


def test_dry_run_does_not_execute(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dry-run calls the read-only planner rather than the executor."""

    monkeypatch.setattr(cli, "doctor", list)
    monkeypatch.setattr(cli, "plan", lambda *_: [{"stage": "cleaning", "action": "reuse", "reason": "valid"}])
    monkeypatch.setattr(cli, "run", lambda *_: (_ for _ in ()).throw(AssertionError("executed")))
    assert cli.main(["run", "--dry-run"]) == 0


def test_failed_run_exit_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed orchestration run gives the shell a failure status."""

    monkeypatch.setattr(cli, "run", lambda *_: {"status": "failed", "duration_seconds": 1, "stages": [{"title": "Audit", "status": "failed"}]})
    assert cli.main(["run"]) == 1


def test_status_is_read_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Status renders stored stage state without invoking run."""

    monkeypatch.setattr(cli, "status", lambda: {"last_successful_run": None, "stages": [], "executive_report_available": False})
    monkeypatch.setattr(cli, "run", lambda *_: (_ for _ in ()).throw(AssertionError("executed")))
    assert cli.main(["status"]) == 0


def test_input_error_is_actionable(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The approved input boundary reports a useful static error."""

    monkeypatch.setattr(cli, "run", lambda *_: (_ for _ in ()).throw(PipelineInputError("approved raw CSV required")))
    assert cli.main(["run", "--input", "elsewhere.csv"]) == 1
    assert "approved raw CSV required" in capsys.readouterr().err
