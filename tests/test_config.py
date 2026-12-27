"""Tests for safe project configuration."""

import pytest

from datarefine.config import PROJECT_ROOT, load_settings


def test_settings_use_project_relative_directories(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings resolve the designated directories from the package root."""

    monkeypatch.setenv("DATAREFINE_MAX_INPUT_FILE_SIZE_MB", "64")
    settings = load_settings()

    assert settings.raw_dir == PROJECT_ROOT / "data" / "raw"
    assert settings.processed_dir == PROJECT_ROOT / "data" / "processed"
    assert settings.rejected_dir == PROJECT_ROOT / "data" / "rejected"
    assert settings.max_input_file_size_bytes == 64 * 1024 * 1024


@pytest.mark.parametrize("value", ["0", "-1", "invalid"])
def test_invalid_size_limit_is_rejected(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """An invalid input limit fails before processing starts."""

    monkeypatch.setenv("DATAREFINE_MAX_INPUT_FILE_SIZE_MB", value)

    with pytest.raises(ValueError, match="must be a positive integer"):
        load_settings()


def test_database_url_is_hidden_from_settings_repr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Accidental representation of settings does not reveal a credential."""

    secret = "postgresql+psycopg2://user:secret@localhost:5432/db"
    monkeypatch.setenv("DATAREFINE_DATABASE_URL", secret)
    settings = load_settings()

    assert settings.database_url == secret
    assert secret not in repr(settings)
