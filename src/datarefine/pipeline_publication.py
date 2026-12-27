"""Guard report publication and bind interactive distributions to raw profiles."""

import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from datarefine.acquisition import sha256_file
from datarefine.gui.reports import _read
from datarefine.pipeline_state import OUTPUT_PATHS

SUPPLEMENT = "reports/quality/profile_distributions.json"


def distribution(root: Path, profile: dict, outputs: dict, cache: dict) -> str:
    """Verify legacy or manifest-bound distributions against the current profile."""
    from datarefine.gui.profile_data import unique, validate

    raw = _read(root, "quality/profile_distributions.json")
    doc = json.loads(raw, object_pairs_hook=unique)
    data = doc["data"]
    digest = hashlib.sha256(raw).hexdigest()
    encoded = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    if (
        set(data) != {"version", "profile", "source", "categories", "bins"}
        or set(data["bins"]) != {"Quantity", "Price"}
        or len(encoded) > 64000
        or doc["sha256"] != hashlib.sha256(encoded).hexdigest()
        or type(data["version"]) is not int
        or data["version"] != 1
        or data["source"] != profile["source_sha256"]
        or data["profile"] != outputs["reports/quality/quality_profile.json"]
        or cache.get("digest", digest) != digest
        or cache.get("generator") != generator(root)
    ):
        raise ValueError("Distribution identity mismatch")
    validate(profile, data)
    return digest


def generator(root: Path) -> str:
    """Track changes to histogram configuration independently of raw statistics."""
    return sha256_file(root / "src/datarefine/profiling_bins.py")


def checked(root: Path, relative: str) -> Path:
    """Refuse linked output paths, including Windows junctions."""
    path = root
    for part in Path(relative).parts:
        path /= part
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("Unexpected link")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Unexpected path")
    return path


@contextmanager
def preserve(root: Path) -> Iterator[dict]:
    """Restore previously published reports on cooperative failure or cancellation."""
    state = {"commit": False}
    marker = checked(root, "reports/pipeline/pipeline_run_summary.json")
    names = [
        SUPPLEMENT,
        "reports/pipeline/stage_cache.json",
        "reports/pipeline/pipeline_execution_report.md",
    ]
    for key in (
        "profiling",
        "cleaning",
        "audit",
        "database_load",
        "analysis",
        "visualization",
    ):
        names.extend(x for x in OUTPUT_PATHS[key] if not x.startswith("data/"))
    with tempfile.TemporaryDirectory(dir=root / "logs") as folder:
        copies = {}
        if marker.is_file():
            for i, name in enumerate(names):
                path = checked(root, name)
                if path.is_file():
                    backup = Path(folder) / str(i)
                    shutil.copyfile(path, backup)
                    copies[name] = backup
        try:
            yield state
        finally:
            if not state["commit"]:
                for name, backup in copies.items():
                    path = checked(root, name)
                    if not path.exists() or sha256_file(path) != sha256_file(backup):
                        os.replace(backup, path)
