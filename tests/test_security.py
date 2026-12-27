"""Security boundaries exercised with synthetic files and static SQL names."""

import os
import subprocess
from decimal import Decimal
from pathlib import Path

import pytest

from datarefine.analysis import reporting
from datarefine.analysis.query_runner import AnalysisError, approved_query
from datarefine.analysis.reporting import _cell
from datarefine.cleaning import pipeline as cleaning_pipeline
from datarefine.database.connection import DatabaseError
from datarefine.database.docker import DockerError, compose_identity
from datarefine.database.load_validation import LoadValidationError, _approved_file
from datarefine.database.migrations import EXPECTED_VERSIONS, _migration_files
from datarefine.validation import InputValidationError, validate_input_file


@pytest.fixture
def paths(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create an approved raw directory and an unrelated synthetic sibling."""

    raw = tmp_path / "data/raw"
    raw.mkdir(parents=True)
    inside = raw / "source.csv"
    inside.write_text("x", encoding="utf-8")
    outside = tmp_path / "data/outside.csv"
    outside.write_text("x", encoding="utf-8")
    return raw, inside, outside


def test_path_traversal_absolute_and_mixed_separators(paths: tuple[Path, Path, Path]) -> None:
    """Only a file directly in the approved tree may be opened."""

    raw, inside, outside = paths
    assert validate_input_file(inside, raw, (".csv",), 100) == inside
    with pytest.raises(InputValidationError, match="traversal"):
        validate_input_file(raw / ".." / "outside.csv", raw, (".csv",), 100)
    with pytest.raises(InputValidationError, match="outside"):
        validate_input_file(outside, raw, (".csv",), 100)
    if os.name == "nt":
        mixed = Path(str(outside).replace("\\", "/", 1))
        with pytest.raises(InputValidationError, match="outside"):
            validate_input_file(mixed, raw, (".csv",), 100)
        with pytest.raises(InputValidationError, match="outside"):
            validate_input_file(Path(r"Z:\unrelated\source.csv"), raw, (".csv",), 100)
        with pytest.raises(InputValidationError, match="outside"):
            validate_input_file(Path(r"\\invalid.example\share\source.csv"), raw, (".csv",), 100)


@pytest.mark.skipif(os.name != "nt", reason="Windows junction test")
def test_junction_escape_is_rejected(paths: tuple[Path, Path, Path]) -> None:
    """A real Windows junction cannot redirect an input outside raw."""

    raw, _, outside = paths
    junction = raw / "redirect"
    command = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(outside.parent)], capture_output=True, text=True, check=False)
    if command.returncode:
        pytest.skip("Creating a Windows junction is unavailable")
    assert junction.is_junction()
    with pytest.raises(InputValidationError, match="junctions"):
        validate_input_file(junction / outside.name, raw, (".csv",), 100)


@pytest.mark.skipif(os.name != "nt", reason="Windows junction test")
def test_migration_junction_is_rejected(tmp_path: Path) -> None:
    """Approved migration names cannot be redirected through a junction."""

    outside = tmp_path / "external"
    outside.mkdir()
    for name in EXPECTED_VERSIONS:
        (outside / name).write_text("-- static\n", encoding="utf-8")
    sql_dir = tmp_path / "project/sql"
    sql_dir.mkdir(parents=True)
    junction = sql_dir / "migrations"
    command = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(outside)], capture_output=True, text=True, check=False)
    if command.returncode:
        pytest.skip("Creating a Windows junction is unavailable")
    with pytest.raises(DatabaseError, match="outside"):
        _migration_files(tmp_path / "project")


def test_processed_link_is_rejected(tmp_path: Path) -> None:
    """The loader refuses a symlink even if it resolves inside processed."""

    processed = tmp_path / "processed"
    processed.mkdir()
    original = processed / "original.csv"
    original.write_text("x", encoding="utf-8")
    link = processed / "cleaned_retail.csv"
    try:
        link.symlink_to(original)
    except (OSError, NotImplementedError):
        pytest.skip("Creating symlinks is unavailable on this host")
    with pytest.raises(LoadValidationError, match="unsupported link"):
        _approved_file(link, processed)


@pytest.mark.parametrize("text", ["=2+2", "+SUM(A1)", "-HYPERLINK(A1)", "@cmd", "\t=1", "\r=1"])
def test_spreadsheet_text_is_escaped(text: str) -> None:
    """Formula-like text is neutralized without changing numeric results."""

    assert str(_cell(text)).startswith("'")
    numeric = _cell(Decimal("-12.345"))
    assert Decimal(str(numeric)) == Decimal("-12.345")
    assert not str(numeric).startswith("'")


def test_query_name_cannot_inject_sql(tmp_path: Path) -> None:
    """Only the eight fixed query names can be used for SQL execution."""

    for name in ("../../outside", "01_monthly_sales_performance;DROP TABLE x", "01_monthly_sales_performance.sql/../x"):
        with pytest.raises(AnalysisError, match="not approved"):
            approved_query(tmp_path, name)


def test_isolated_compose_identity_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unexpected Docker names cannot be selected by configuration."""

    for key in ("DATAREFINE_COMPOSE_PROJECT", "DATAREFINE_POSTGRES_CONTAINER", "DATAREFINE_ISOLATED_RUN"):
        monkeypatch.delenv(key, raising=False)
    assert compose_identity() == ("datarefine", "datarefine-postgres")
    monkeypatch.setenv("DATAREFINE_ISOLATED_RUN", "1")
    monkeypatch.setenv("DATAREFINE_COMPOSE_PROJECT", "datarefine-isolated-1234abcd")
    monkeypatch.setenv("DATAREFINE_POSTGRES_CONTAINER", "datarefine-isolated-1234abcd-postgres")
    assert compose_identity() == ("datarefine-isolated-1234abcd", "datarefine-isolated-1234abcd-postgres")
    monkeypatch.setenv("DATAREFINE_POSTGRES_CONTAINER", "datarefine-postgres")
    with pytest.raises(DockerError, match="invalid"):
        compose_identity()


def test_analysis_publish_failure_restores_prior_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A mid-publication error leaves every previously valid SQL output intact."""

    staging = tmp_path / "staging"
    destination = tmp_path / "analysis"
    staging.mkdir()
    destination.mkdir()
    names = (*reporting.OUTPUTS.values(), "analysis_summary.json", "sql_findings.md")
    for name in names:
        (staging / name).write_text("new", encoding="utf-8")
        (destination / name).write_text("old", encoding="utf-8")
    replace = os.replace
    calls = 0

    def fail_second(source: Path, target: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("synthetic write failure")
        replace(source, target)

    monkeypatch.setattr(reporting.os, "replace", fail_second)
    with pytest.raises(AnalysisError, match="publication failed"):
        reporting._commit_analysis(staging, destination)
    assert all((destination / name).read_text(encoding="utf-8") == "old" for name in names)


def test_cleaning_publish_failure_restores_prior_pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A rejected-file rename failure restores the prior processed output."""

    processed = tmp_path / "processed"
    rejected = tmp_path / "rejected"
    processed.mkdir()
    rejected.mkdir()
    old_processed = processed / "cleaned_retail.csv"
    old_rejected = rejected / "quarantined_retail.csv"
    new_processed = processed / "new.csv"
    new_rejected = rejected / "new.csv"
    for path, content in ((old_processed, "old processed"), (old_rejected, "old rejected"), (new_processed, "new processed"), (new_rejected, "new rejected")):
        path.write_text(content, encoding="utf-8")
    replace = os.replace
    calls = 0

    def fail_second(source: Path, target: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("synthetic write failure")
        replace(source, target)

    monkeypatch.setattr(cleaning_pipeline.os, "replace", fail_second)
    with pytest.raises(cleaning_pipeline.CleaningError, match="publication failed"):
        cleaning_pipeline._publish_pair(new_processed, old_processed, new_rejected, old_rejected)
    assert old_processed.read_text(encoding="utf-8") == "old processed"
    assert old_rejected.read_text(encoding="utf-8") == "old rejected"
