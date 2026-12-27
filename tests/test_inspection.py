"""Read-only inspection must never become an execution cache."""

from pathlib import Path

import pytest

from datarefine import pipeline_state as state
from datarefine.config import DatabaseSettings, load_settings


def test_changed_artifact_aborts_inspection(tmp_path: Path) -> None:
    """A same-length edit cannot pass the end-of-request SHA-256 check."""
    source = tmp_path / "source.csv"
    source.write_bytes(b"test")
    with pytest.raises(ValueError, match="changed"), state.inspection():
        first = state.sha256_file(source)
        source.write_bytes(b"edit")
    assert state.sha256_file(source) != first
    with state.inspection():
        assert state.sha256_file(source) != first


def test_bounded_hash_lifetime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Share digest reads only in one scope, with an independent final read."""
    source = tmp_path / "source.csv"
    source.write_bytes(b"sample")
    calls = []
    digest = state._digest

    def counted(path: Path) -> str:
        calls.append(path)
        return digest(path)

    monkeypatch.setattr(state, "_digest", counted)
    with state.inspection():
        for _ in range(6):
            assert state.sha256_file(source) == digest(source)
        assert len(calls) == 1
    assert len(calls) == 2
    state.sha256_file(source)
    state.sha256_file(source)
    assert len(calls) == 4


def test_only_successful_matching_setup_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retry failures and recheck after identity changes and at every new request."""
    settings = load_settings()
    db = DatabaseSettings("fixture", "test", "")
    other = DatabaseSettings("other", "test", "")
    calls = []

    def verify(_settings: object, identity: DatabaseSettings) -> dict:
        calls.append(identity.database)
        if len(calls) == 1:
            raise ConnectionError
        return {"database": identity.database}

    monkeypatch.setattr(state, "_database_setup", verify)
    with state.inspection():
        with pytest.raises(ConnectionError):
            state.validate_stage("database_setup", settings, db)
        for _ in range(2):
            assert (
                state.validate_stage("database_setup", settings, db)["database"]
                == "fixture"
            )
        assert (
            state.validate_stage("database_setup", settings, other)["database"]
            == "other"
        )
    with state.inspection():
        state.validate_stage("database_setup", settings, db)
    state.validate_stage("database_setup", settings, db)
    assert calls == ["fixture", "fixture", "other", "fixture", "fixture"]
