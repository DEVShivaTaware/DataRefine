"""Closed protocol, local history, and distribution reuse tests."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from datarefine.config import PROJECT_ROOT
from datarefine.pipeline import pipeline_lock, utc_now
from datarefine.pipeline_events import KEYS, Decoder, history, remember, summary
from datarefine.pipeline_publication import (
    SUPPLEMENT,
    distribution,
    generator,
    preserve,
)


def line(
    seq: int = 1,
    kind: str = "start",
    key: str = "",
    state: str = "run",
    **changes: object,
) -> bytes:
    """Construct test frames independent of host files."""
    event = {
        "v": 1,
        "run": "a" * 32,
        "seq": seq,
        "kind": kind,
        "key": key,
        "state": state,
        "duration": 0,
        "elapsed": 1,
        "at": utc_now(),
        "rows": 0,
        "record": None,
    }
    event.update(changes)
    return json.dumps(event).encode()


@pytest.mark.parametrize(
    "bad",
    [
        b"{",
        b" " * 2049,
        line(v=True),
        line(run="secret"),
        line(2),
        line(at="yesterday"),
        line(state="unknown"),
        line(rows=-2),
        line(elapsed=float("nan")),
        line(token="credential"),
        line(duration=1),
        line().replace(b"{", b'{"seq":1,', 1),
    ],
)
def test_fail_closed(bad: bytes) -> None:
    """Reject malformed data, extra fields and out-of-range measurements."""
    with pytest.raises(ValueError):
        Decoder("run").accept(bad)


def test_order_and_identity() -> None:
    """Reject premature completion, missing stages and stale senders."""
    decoder = Decoder("run")
    decoder.accept(line())
    for data in (
        line(2, "stage", KEYS[0], "completed"),
        line(2, "stage", KEYS[1], "running"),
        line(2, "stage", KEYS[0], "running", run="b" * 32),
        line(2, "end", "", "completed"),
    ):
        with pytest.raises(ValueError):
            decoder.accept(data)
    for i, key in enumerate(KEYS):
        decoder.accept(line(2 * i + 2, "stage", key, "running"))
        decoder.accept(
            line(
                2 * i + 3,
                "stage",
                key,
                "completed",
                rows=4 if key == "raw_validation" else 0,
            )
        )
    decoder.accept(line(24, "end", "", "completed"))
    assert decoder.done
    with pytest.raises(ValueError):
        decoder.accept(line(25, "end", "", "completed"))


def test_history(tmp_path: Path) -> None:
    """Retain only the latest twenty safe projections."""
    report = json.loads(
        (PROJECT_ROOT / "reports/pipeline/pipeline_run_summary.json").read_bytes()
    )
    report["secret"] = "do-not-forward"
    for i in range(22):
        report["pipeline_run_id"] = f"{i:032x}"
        remember(tmp_path, report)
    records = history(tmp_path)
    assert len(records) == 20 and records[0] == summary(report)
    assert "do-not-forward" not in json.dumps(records)
    report["source_sha256"] = "invalid"
    with pytest.raises(ValueError):
        summary(report)


def test_restore_prior_generation(tmp_path: Path) -> None:
    """Rollback changed analytical files on failure and keep successful releases."""
    (tmp_path / "logs").mkdir()
    (tmp_path / "reports/pipeline").mkdir(parents=True)
    (tmp_path / "reports/pipeline/pipeline_run_summary.json").write_bytes(b"{}")
    target = tmp_path / SUPPLEMENT
    target.parent.mkdir()
    target.write_bytes(b"previous")
    with pytest.raises(OSError), preserve(tmp_path):
        target.write_bytes(b"partial")
        raise OSError
    assert target.read_bytes() == b"previous"
    with preserve(tmp_path) as state:
        target.write_bytes(b"new")
        state["commit"] = True
    assert target.read_bytes() == b"new"


def test_supplement_identity(tmp_path: Path) -> None:
    """Validate a private copy, then simulate stale configuration and corruption."""
    for name in (SUPPLEMENT, "src/datarefine/profiling_bins.py"):
        target = tmp_path / name
        target.parent.mkdir(parents=True)
        shutil.copyfile(PROJECT_ROOT / name, target)
    raw = "reports/quality/quality_profile.json"
    profile = json.loads((PROJECT_ROOT / raw).read_bytes())
    manifest = json.loads(
        (PROJECT_ROOT / "reports/pipeline/pipeline_run_summary.json").read_bytes()
    )
    outputs = next(
        x["output_artifacts"] for x in manifest["stages"] if x["key"] == "profiling"
    )
    info = {"generator": generator(tmp_path)}
    info["digest"] = distribution(tmp_path, profile, outputs, info)
    assert distribution(tmp_path, profile, outputs, info) == info["digest"]
    for cache in ({**info, "generator": "bad"}, {**info, "digest": "bad"}):
        with pytest.raises(ValueError):
            distribution(tmp_path, profile, outputs, cache)
    with pytest.raises(ValueError):
        distribution(tmp_path, profile, {raw: "stale"}, info)
    (tmp_path / SUPPLEMENT).write_bytes(b"{")
    with pytest.raises(ValueError):
        distribution(tmp_path, profile, outputs, info)


def test_process_contention(tmp_path: Path) -> None:
    """A real second process cannot displace an existing writer."""
    cmd = [
        sys.executable,
        "-c",
        """from datarefine.pipeline import pipeline_lock,PipelineLockError
import sys
from pathlib import Path
try:
    with pipeline_lock(Path(sys.argv[1])):
        pass
except PipelineLockError:
    sys.exit(17)
""",
        str(tmp_path),
    ]
    with pipeline_lock(tmp_path):
        assert subprocess.run(cmd, timeout=40, check=False).returncode == 17
    assert subprocess.run(cmd, timeout=40, check=False).returncode == 0
