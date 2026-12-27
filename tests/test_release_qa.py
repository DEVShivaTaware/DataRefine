"""Phase 21 isolated file, privacy, lifecycle and resource regressions."""

import csv
import os
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from datarefine.gui.page_export import safe_text
from datarefine.tabular import Issue, library, source, storage
from datarefine.tabular.charts import chart


@pytest.mark.parametrize(
    "payload",
    [b"\xff", b"\x00", b"\x07", b"\x1b", b"\x7f", b"x" * 4097, b'"truncated', b"a,b"],
)
def test_reject_bad_cells(tmp_path: Path, payload: bytes) -> None:
    """Do not coerce malformed records or console controls."""
    file = tmp_path / "bad.csv"
    file.write_bytes(b"field\n" + payload + b"\n")
    with pytest.raises((ValueError, csv.Error)):
        source.read(file, {"delimiter": ","}, False)


@pytest.mark.parametrize(
    "content",
    [
        b"<Relationships><Relationship TargetMode='External' Target='test'/></Relationships>",
        b'<Relationships><Relationship TargetMode = "Extern&#97;l" Target="target"/></Relationships>',
        b"<Relationships><Relationship Target='//invalid'/></Relationships>",
        b"<Relationships><Relationship Target='file:private'/></Relationships>",
        b"<Relationships><Relationship/></Relationships>",
        b"broken",
    ],
)
def test_relationships(tmp_path: Path, content: bytes) -> None:
    """Use parsed attribute values independently of quotes or character references."""
    file = tmp_path / "links.xlsx"
    with zipfile.ZipFile(file, "x") as book:
        book.writestr("_rels/.rels", content)
    with pytest.raises(ValueError):
        source.inspect_book(file)


def test_private_fields(tmp_path: Path) -> None:
    """Keep deliberate test markers in the original and private copy only."""
    original = tmp_path / "a ; $ harmless.csv"
    original.write_bytes(
        b"""units,email,region,region\n2,canary@example.invalid,North,"line\nbreak"\n3,canary@example.invalid,West,East\n"""
    )
    snapshot = tmp_path / "copy.csv"
    _, preview = library.prepare(original, snapshot, {}, lambda: None)
    columns = preview["columns"]
    assert preview["duplicateHeaders"] == 1 and columns[1]["role"] == "Sensitive"
    assert "canary" not in str(preview)
    for col in columns:
        col.pop("sample")
    report, rows, audit = library.review(
        snapshot, preview, columns, False, lambda: None, lambda _: None
    )
    graph = chart(report, rows, {})
    assert "canary" not in str((report, rows, audit, graph))
    assert original.read_bytes() == snapshot.read_bytes()


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1e999", "1e-99", "-Infinity"])
def test_number_limits(value: str) -> None:
    with pytest.raises(Issue):
        source.parse(value, "Decimal", source.OPTIONS)


@pytest.mark.parametrize("value", ["=1", " +1", "-1", "@test", "\t1", "\r1"])
def test_formula_text(value: str) -> None:
    assert safe_text(value).startswith("'")
    assert source.parse("-1", "Integer", source.OPTIONS) == -1


def test_disk_and_replacement(tmp_path: Path, monkeypatch) -> None:
    """Inject low capacity and a source change during stabilization."""
    origin = tmp_path / "sample.csv"
    dest = tmp_path / "capture.csv"
    origin.write_bytes(b"a\n1\n")
    with monkeypatch.context() as m:
        m.setattr(source.shutil, "disk_usage", lambda _: SimpleNamespace(free=1024))
        with pytest.raises(Issue, match="disk"):
            source.capture(origin, dest)
    monkeypatch.setattr(
        source.time, "sleep", lambda _: origin.write_bytes(b"a\n1\n2\n")
    )
    with pytest.raises(Issue, match="changing"):
        source.capture(origin, dest)
    assert not dest.exists()
    monkeypatch.undo()
    with pytest.raises(FileExistsError):
        source.capture(origin, origin, 0)
    assert origin.read_bytes() == b"a\n1\n2\n"


def test_sparse_limit(tmp_path: Path) -> None:
    p = tmp_path / "oversized.csv"
    with p.open("wb") as f:
        f.truncate(source.MAX + 1)
    with pytest.raises(Issue):
        source.identity(p)


@pytest.mark.parametrize("nested", [True, False])
def test_recovery_foreign_file(tmp_path: Path, nested: bool) -> None:
    """Reject unexpected inventory before calling storage or removing files."""
    home, state = library.create(tmp_path, "Example", tmp_path / "sample.csv")
    state.update(pending="a" * 32, archived=True)
    folder = home / state["pending"]
    folder.mkdir()
    foreign = (folder if nested else home) / "unrelated.txt"
    foreign.write_bytes(b"keep")
    with pytest.raises(Issue):
        library.recover(home, state)
    with pytest.raises(Issue):
        library.check_inventory(home, state, removing=True)
    assert foreign.read_bytes() == b"keep" and state["pending"]


def test_shared_snapshot(tmp_path: Path) -> None:
    home, state = library.create(tmp_path, "Example", tmp_path / "sample.csv")
    state["pending"] = "b" * 32
    folder = home / state["pending"]
    folder.mkdir()
    src = tmp_path / "sample.csv"
    src.write_bytes(b"a\n1\n")
    os.link(src, folder / "source.csv")
    with pytest.raises(Issue):
        library.recover(home, state)
    assert src.read_bytes() == b"a\n1\n"


def test_wrong_owner(tmp_path: Path, monkeypatch) -> None:
    calls = []

    def stub(home, *args):
        calls.append(args[0])
        return "foreign"

    monkeypatch.setattr(storage, "run", stub)
    with pytest.raises(Issue):
        storage.remove(tmp_path / ("a" * 32))
    assert calls == ["ps", "inspect"]


@pytest.mark.parametrize("bad", ["../x", "other.schema", "' or true", "a" * 33])
def test_identifier_tokens(bad: str) -> None:
    with pytest.raises(Issue):
        storage.schema(bad)
