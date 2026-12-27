"""Explicit, bounded extension of the raw profiler for interactive distributions."""

import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from datarefine.acquisition import sha256_file
from datarefine.config import load_settings
from datarefine.gui.reports import _read
from datarefine.profiling import CHUNK_ROWS, ProfileError
from datarefine.validation import validate_csv_file


def generate(*, pipeline: bool = False) -> Path:
    """Publish one checksum-bound supplement without changing pipeline outputs."""
    settings = load_settings()
    root = settings.project_root
    raw = settings.raw_dir / "online_retail_ii.csv"
    profile = _read(root, "quality/quality_profile.json")
    digest = hashlib.sha256(profile).hexdigest()
    if pipeline:
        from datarefine.pipeline_state import validate_stage

        meta = validate_stage("raw_validation", settings)
        if validate_stage("profiling", settings) != json.loads(profile):
            raise ProfileError("Profile changed")
    else:
        run = json.loads(_read(root, "pipeline/pipeline_run_summary.json"))
    p = json.loads(profile)
    n = validate_csv_file(raw, settings.raw_dir, settings.max_input_file_size_bytes)
    if pipeline:
        if not (n == p["row_count"] == meta["combined_record_count"]
                and sha256_file(raw) == p["source_sha256"] == meta["generated_csv_sha256"]):
            raise ProfileError("Source mismatch")
    elif not (
        run["status"] == "completed"
        and n == p["row_count"] == run["input_record_count"]
        and sha256_file(raw) == p["source_sha256"] == run["source_sha256"]
        and any(
            s["output_artifacts"].get("reports/quality/quality_profile.json") == digest
            for s in run["stages"]
        )
    ):
        raise ProfileError("Unverified source")
    stats = p["extended"]["numeric_descriptive"]
    nums = ("Quantity", "Price")
    counts = {k: Counter() for k in ("Invoice", "StockCode", "Description", "Country")}
    bins = {}
    for name in nums:
        s = stats[name]
        bins[name] = {
            "below": 0,
            "above": 0,
            "first": s["maximum"],
            "last": s["minimum"],
        }
        for scale, lo, hi, length in (
            ("linear", s["minimum"], s["maximum"], 80),
            ("central", s["iqr_lower_fence"], s["iqr_upper_fence"], 36),
        ):
            bins[name][scale] = {
                "edges": np.linspace(lo, hi, length + 1).tolist(),
                "counts": [0] * length,
            }
    with pd.read_csv(
        raw, dtype=str, na_filter=False, usecols=[*counts, *nums], chunksize=CHUNK_ROWS
    ) as chunks:
        for frame in chunks:
            for name, counter in counts.items():
                counter.update(x for x in frame[name] if x)
                if len(counter) > 100000:
                    raise ProfileError("Category limit exceeded")
            for name in nums:
                values = frame[name].to_numpy(dtype=float)
                if not np.isfinite(values).all():
                    raise ProfileError("Invalid number")
                b = bins[name]
                b["below"] += int((values < b["central"]["edges"][0]).sum())
                b["above"] += int((values > b["central"]["edges"][-1]).sum())
                edges = b["central"]["edges"]
                inside = values[(values >= edges[0]) & (values <= edges[-1])]
                if inside.size:
                    b["first"] = min(b["first"], float(inside.min()))
                    b["last"] = max(b["last"], float(inside.max()))
                for key in ("linear", "central"):
                    hist = b[key]
                    hist["counts"] = (
                        np.histogram(values, hist["edges"])[0] + hist["counts"]
                    ).tolist()
    categories = {}
    for key, counter in counts.items():
        top = counter.most_common(8)
        categories[key] = {
            "top": top,
            "total": counter.total(),
            "distinct": len(counter),
        }
    for name, b in bins.items():
        if (
            sum(b["linear"]["counts"]) != n
            or b["first"] != stats[name]["lower_whisker"]
            or b["last"] != stats[name]["upper_whisker"]
            or b["below"] + b["above"] != stats[name]["iqr_outlier_count"]
            or sum(b["central"]["counts"]) + b["below"] + b["above"] != n
        ):
            raise ProfileError("Histogram mismatch")
    payload = {
        "version": 1,
        "profile": digest,
        "source": p["source_sha256"],
        "bins": bins,
        "categories": categories,
    }
    result = json.dumps(payload, sort_keys=True, allow_nan=False).encode()
    if len(result) > 64000 or sha256_file(raw) != p["source_sha256"]:
        raise ProfileError("Source changed or payload too large")
    target = root / "reports/quality/profile_distributions.json"
    if target.is_symlink() or any(
        x.is_symlink() or getattr(x, "is_junction", lambda: False)()
        for x in (target.parent, target.parent.parent)
    ):
        raise ProfileError("Unexpected link")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(
                json.dumps(
                    {"data": payload, "sha256": hashlib.sha256(result).hexdigest()},
                    indent=2,
                    sort_keys=True,
                ).encode()
            )
        if _read(root, "quality/quality_profile.json") != profile:
            raise ProfileError("Profile changed")
        tmp.replace(target)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    print("Generated", generate().name)
