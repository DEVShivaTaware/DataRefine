"""Allowlisted aggregate reports, bounded previews and atomic publication."""

import base64
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QImage
from PySide6.QtPdf import QPdfDocument

from datarefine.analysis.query_runner import OUTPUTS, SCHEMAS
from datarefine.gui.page_export import destination, safe_text
from datarefine.gui.reports import _read
from datarefine.gui.snapshot import Stale, require, snapshot

RUN = "pipeline/pipeline_run_summary.json"
SUPPLEMENT = "quality/profile_distributions.json"
CATEGORIES = {
    "Data quality": [
        "quality/" + f
        for f in [
            "quality_profile.json",
            "quality_profile.md",
            "cleaning_summary.json",
            "cleaning_operations.json",
            "before_after_comparison.csv",
            "duplicate_policy_comparison.json",
            "data_quality_report.md",
            "profile_distributions.json",
            "cleaned_profile.json",
        ]
    ],
    "Business analytics": [
        "analysis/sql_findings.md",
        *["analysis/" + f for f in OUTPUTS.values()],
    ],
    "Database": [
        "quality/" + f
        for f in [
            "database_load_summary.json",
            "database_reconciliation.json",
            "database_load_report.md",
        ]
    ],
    "Visualizations": [
        "charts/" + f + ".png"
        for f in [
            "monthly_sales_performance",
            "top_10_product_performance",
            "product_sales_concentration",
        ]
    ]
    + [
        "charts/profiling/" + f + ".png"
        for f in [
            "01_missing_value_percentages",
            "02_quantity_distribution",
            "03_price_distribution",
            "04_quantity_iqr_boxplot",
            "05_price_iqr_boxplot",
            "06_monthly_transaction_volume",
            "07_top_ten_countries",
            "08_hourly_transaction_activity",
        ]
    ],
    "Executive": ["analysis/executive_findings.pdf", "analysis/executive_findings.md"],
    "Pipeline & verification": [
        RUN,
        "pipeline/pipeline_execution_report.md",
        "quality/test_summary.json",
        "quality/security_audit.json",
        "quality/reproducibility_benchmark.json",
    ],
}
BOOK = {name: cat for cat, files in CATEGORIES.items() for name in files}
HEADERS = {"analysis/" + f: list(SCHEMAS[k]) for k, f in OUTPUTS.items()}
HEADERS["quality/before_after_comparison.csv"] = [
    "metric",
    "raw_value",
    "processed_value",
    "absolute_change",
    "percentage_change",
    "denominator",
    "metric_definition",
    "interpretation",
]
BLOCKED = re.compile(
    r"(?i)<\s*(script|iframe|svg|object)|javascript:|!\[|https?://|password|customer_hmac_key|customer_key[\"']?\s*[:=]\s*[\"']?(?!nullable_hmac)\w|customer[_ ]id[\"']?\s*[:=]\s*[\"']?\d{5}\b|[a-z]:\\|[\x00\x1b]"
)


def sha(raw: bytes) -> str:
    """Digest original bytes before decoding."""
    return hashlib.sha256(raw).hexdigest()


def csv_data(headers: list, rows: list) -> bytes:
    """Escape textual formulas while preserving signed decimal strings."""
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(headers)
    for row in rows:
        require(len(row) == len(headers))
        writer.writerow(
            [
                v
                if re.fullmatch(r"-?\d+(\.\d+)?", v)
                and h not in ("reference_description", "stock_code", "country")
                else safe_text(v)
                for h, v in zip(headers, row, strict=True)
            ]
        )
    return out.getvalue().encode("utf-8-sig")


def guard_media(raw: bytes, pdf: bool) -> None:
    """Reject unsupported media and active PDF features before Qt decoding."""
    if pdf:
        require(raw.startswith(b"%PDF-1.4") and raw.rstrip().endswith(b"%%EOF"))
        names = re.sub(rb"#([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]), raw)
        require(
            not re.search(
                rb"/(?:JS\b|JavaScript|OpenAction|AA\b|Launch|EmbeddedFile|URI|RichMedia|XFA|AcroForm|GoToR|Encrypt|ObjStm|SubmitForm|ImportData|FileSpec)",
                names,
                re.IGNORECASE,
            )
        )
    else:
        require(
            raw.startswith(b"\x89PNG\r\n\x1a\n")
            and raw[12:16] == b"IHDR"
            and raw[-8:-4] == b"IEND"
        )
        w, h = (int.from_bytes(raw[i : i + 4], "big") for i in (16, 20))
        require(0 < w <= 8000 and 0 < h <= 8000 and w * h <= 18000000)


def picture(raw: bytes, pdf: bool) -> str:
    """Rasterize a single report page or a bounded PNG without a browser."""
    guard_media(raw, pdf)
    if pdf:
        buf = QBuffer()
        buf.setData(raw)
        buf.open(QIODevice.ReadOnly)
        doc = QPdfDocument(None)
        doc.load(buf)
        require(doc.pageCount() == 1)
        image = doc.render(0, QSize(960, 1358))
        doc.close()
    else:
        image = QImage.fromData(raw, "PNG").scaled(
            1280, 900, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
    target = QBuffer()
    target.open(QIODevice.WriteOnly)
    require(not image.isNull() and image.save(target, "PNG"))
    return "data:image/png;base64," + base64.b64encode(target.data()).decode("ascii")


def manifest(root: Path) -> tuple:
    """Bind inventory generation to a completed orchestration."""
    raw = _read(root, RUN)
    run = json.loads(raw)
    require(
        re.fullmatch("[0-9a-f]{32}", run["pipeline_run_id"])
        and re.fullmatch("[0-9a-f]{64}", run["source_sha256"])
    )
    datetime.fromisoformat(run["completed_at_utc"])
    require(re.fullmatch(r"[0-9T:+.Z-]{10,40}", run["completed_at_utc"]))
    hashes = {
        k.removeprefix("reports/"): v
        for stage in run["stages"]
        for k, v in stage["output_artifacts"].items()
    }
    return raw, run, hashes


def content(root: Path, name: str, run: dict, hashes: dict) -> tuple:
    """Check the selected bytes independently on every access."""
    if name not in BOOK:
        raise ValueError
    raw = _read(root, name)
    digest = sha(raw)
    if name in hashes and digest != hashes[name]:
        raise RuntimeError
    historical = name in CATEGORIES["Pipeline & verification"]
    require(historical or name == SUPPLEMENT or name in hashes)
    status = "Verified" if name in hashes and not historical else "Unverified"
    ext = Path(name).suffix
    view = {}
    if ext in (".pdf", ".png"):
        require(status == "Verified")
        guard_media(raw, ext == ".pdf")
    elif ext == ".csv":
        rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        header = next(rows)
        require(header == HEADERS[name])
        records = []
        for row in rows:
            require(
                len(records) < 10000
                and len(row) == len(header)
                and all(
                    len(x) <= 512 and not re.search("[a-fA-F0-9]{64}", x) for x in row
                )
            )
            records.append(row)
        view = {"headers": header, "rows": records[:100], "more": len(records) > 100}
        raw = csv_data(header, records)
    elif ext == ".json":
        obj = json.loads(raw)
        require(isinstance(obj, dict))
        if name == SUPPLEMENT:
            d = obj["data"]
            require(
                sha(json.dumps(d, sort_keys=True, allow_nan=False).encode())
                == obj["sha256"]
            )
            if (
                d["source"] != run["source_sha256"]
                or d["profile"] != hashes["quality/quality_profile.json"]
            ):
                raise Stale
        if any(
            obj.get(k, run[k]) != run[k] for k in ("processed_sha256", "source_sha256")
        ):
            raise Stale
        for key, component in (
            ("cleaning_run_id", "cleaning"),
            ("audit_run_id", "audit"),
            ("run_id", "database_load"),
        ):
            if key in obj and obj[key] != run["component_run_ids"][component]:
                raise Stale
        for field in (
            "generated_at_utc",
            "profiled_at_utc",
            "audit_timestamp_utc",
            "completed_at_utc",
            "assessment_date",
        ):
            if field in obj:
                view["generated"] = datetime.fromisoformat(obj[field]).isoformat()
                break
        if status == "Unverified":
            # No trusted publication hash. Project only known summary measures.
            fields = [
                "input_record_count",
                "processed_record_count",
                "loaded_record_count",
                "chart_count",
                "duration_seconds",
                "sql_analytical_query_count",
                "cold_run_seconds",
                "warm_run_seconds",
                "complete_elapsed_seconds",
                "passed",
                "failed",
                "skipped",
            ]
            summary = {
                k: x[k]
                for x in (obj, obj.get("pytest", {}), obj.get("test_counts", {}))
                for k in fields
                if k in x and type(x[k]) in (float, int)
            }
            if name == SUPPLEMENT:
                summary = {"Sections": len(d), "Source matched": True}
            require(summary)
            raw = json.dumps(summary, indent=2, allow_nan=False).encode()
        decoded = json.dumps(
            json.loads(raw), indent=2, ensure_ascii=False, allow_nan=False
        )
        view["text"] = decoded[:32000]
    else:
        require(status == "Verified" or name == "pipeline/pipeline_execution_report.md")
        if status == "Unverified":
            require(run["pipeline_run_id"] in raw.decode())
            view["text"] = (
                "Execution summary from the local manifest\n"
                + str(len(run["stages"]))
                + " stages  â€¢  "
                + str(float(run["duration_seconds"]))
                + " seconds"
            )
        else:
            view["text"] = raw.decode("utf-8")[:32000]
    if ext not in (".pdf", ".png"):
        text = raw.decode("utf-8-sig")
        require(not BLOCKED.search(text) and not BLOCKED.search(view.get("text", "")))
        if ext == ".md":
            require(
                set(re.findall("[a-fA-F0-9]{64}", text))
                <= {run["source_sha256"], run["processed_sha256"]}
            )
        if ext == ".json":
            require(not BLOCKED.search(decoded))
            require(
                not re.search(
                    r'"(?:customer_id|customer_key|customer_pseudonym|customer id)"\s*:\s*"(?!nullable_hmac_sha256_hex_text"|identifier text")\d+',
                    decoded,
                    re.IGNORECASE,
                )
            )
            for line in decoded.splitlines():
                if re.search("[a-f0-9]{64}", line, re.IGNORECASE):
                    require("sha256" in line or "checksum" in line or (name==SUPPLEMENT and any(digest in line for digest in (d["source"],d["profile"]))))
    for key in (
        "POSTGRES_PASSWORD",
        "DB_ANALYST_PASSWORD",
        "DB_WRITER_PASSWORD",
        "DB_MIGRATION_PASSWORD",
        "CUSTOMER_HMAC_KEY",
    ):
        secret = os.getenv(key)
        if secret and len(secret) >= 16:
            require(
                secret.encode() not in raw and (ext != ".json" or secret not in decoded)
            )
    return digest, status, view, raw


def inventory(root: Path) -> dict:
    """Show individual failures, keeping unbound summaries separate."""
    original, run, hashes = manifest(root)
    try:
        snapshot(root)
        stale = False
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
        stale = True
    items = []
    for name, category in BOOK.items():
        path = Path(name)
        display = {}
        digest = ""
        size = 0
        try:
            digest, status, display, _ = content(root, name, run, hashes)
            size = len(_read(root, name))
            if stale and status == "Verified":
                status = "Stale"
        except FileNotFoundError:
            status = "Missing"
        except RuntimeError:
            status = "Corrupted"
        except Stale:
            status = "Stale"
        except (OSError, ValueError, KeyError, TypeError, StopIteration):
            status = "Incompatible"
        items.append(
            {
                "key": name,
                "title": path.stem.replace("_", " ").title(),
                "group": category,
                "ext": path.suffix[1:].upper(),
                "size": size,
                "generated": display.get("generated", ""),
                "status": status,
                "digest": digest,
            }
        )
    if _read(root, RUN) != original:
        raise Stale
    return {
        "items": items,
        "run": run["pipeline_run_id"],
        "dataset": run["source_sha256"],
        "time": run["completed_at_utc"],
        "version": sha(original),
        "stale": stale,
    }


def open_report(
    root: Path, item: dict, version: str, export: bool = False
) -> dict | bytes:
    """Bind previews and exports to the exact selected revision."""
    raw, run, hashes = manifest(root)
    require(sha(raw) == version)
    name = item["key"]
    digest, status, view, data = content(root, name, run, hashes)
    require(item["digest"] == digest and item["status"] == status)
    if status == "Verified":
        snapshot(root)
    if name.endswith((".png", ".pdf")):
        view["image"] = picture(data, name.endswith(".pdf"))
    require(_read(root, RUN) == raw)
    if export:
        require(status == "Verified")
        return data
    return view


def write_file(
    path: Path, expected: os.stat_result | None, data: bytes, stop: Event, ext: str
) -> None:
    """Install a complete checked copy, never overwriting an unexpected file."""
    require(
        ext in (".csv", ".md", ".json", ".pdf", ".png")
        and destination(path, ext) == expected
    )
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(data)
        require(
            destination(path, ext) == expected and sha(temp.read_bytes()) == sha(data)
        )
        if stop.is_set():
            raise InterruptedError
        if expected is None:
            os.link(temp, path)
        else:
            os.replace(temp, path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)
