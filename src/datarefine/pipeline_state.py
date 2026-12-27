"""Read-only artifact identities and conservative stage-cache decisions."""

import hashlib
import hmac
import json
import os
import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from PIL import Image

from datarefine.acquisition import CSV_NAME, WORKBOOK_NAME
from datarefine.acquisition import sha256_file as _digest
from datarefine.analysis.query_runner import OUTPUTS
from datarefine.cleaning.privacy import load_hmac_key
from datarefine.config import (
    PROJECT_ROOT,
    DatabaseSettings,
    Settings,
    load_database_settings,
)
from datarefine.currency import CURRENCY
from datarefine.database.connection import transaction
from datarefine.database.docker import (
    _run,
    compose_identity,
    find_docker,
    verify_binding,
    verify_docker,
)
from datarefine.database.verify import verify_database
from datarefine.validation import (
    EXPECTED_COLUMNS,
    validate_workbook_file,
)

CACHE_NAME = "stage_cache.json"
LEGACY_REUSE = {"acquisition", "cleaning", "audit", "database_setup", "database_load"}
CODE_PATHS = {
    "profiling": ("scripts/profile_dataset.py", "src/datarefine/profiling.py", "src/datarefine/profiling_extended.py", "src/datarefine/profiling_charts.py", "src/datarefine/quality_assessment.py"),
    "cleaning": ("scripts/clean_dataset.py", "src/datarefine/cleaning", "src/datarefine/validation.py"),
    "audit": ("scripts/audit_dataset.py", "src/datarefine/audit.py"),
    "database_load": ("scripts/load_database.py", "src/datarefine/database/load_validation.py", "src/datarefine/database/loader.py", "src/datarefine/database/staging.py", "src/datarefine/database/reconciliation.py"),
    "analysis": ("scripts/run_analysis.py", "src/datarefine/analysis/query_runner.py", "src/datarefine/analysis/metrics.py", "src/datarefine/analysis/reporting.py", "sql/analysis"),
    "visualization": ("scripts/generate_visualizations.py", "src/datarefine/analysis/visualization.py", "src/datarefine/analysis/executive.py"),
}
INPUT_PATHS = {
    "profiling": ("data/raw/online_retail_ii.csv", "reports/quality/dataset_metadata.json"),
    "cleaning": ("data/raw/online_retail_ii.csv", "reports/quality/quality_profile.json"),
    "audit": ("data/raw/online_retail_ii.csv", "data/processed/cleaned_retail.csv", "data/rejected/quarantined_retail.csv", "reports/quality/cleaning_operations.json"),
    "database_load": ("data/processed/cleaned_retail.csv", "reports/quality/cleaning_summary.json"),
    "analysis": ("reports/quality/database_load_summary.json", "data/processed/cleaned_retail.csv"),
    "visualization": ("reports/analysis/analysis_summary.json", *tuple(f"reports/analysis/{name}" for name in OUTPUTS.values())),
}
OUTPUT_PATHS = {
    "acquisition": ("data/raw/online_retail_II.xlsx", "data/raw/online_retail_ii.csv", "reports/quality/dataset_metadata.json"),
    "profiling": ("reports/quality/quality_profile.json", "reports/quality/quality_profile.md", "docs/DATA_QUALITY_ASSESSMENT.md", *tuple(f"reports/charts/profiling/{name}.png" for name in ("01_missing_value_percentages", "02_quantity_distribution", "03_price_distribution", "04_quantity_iqr_boxplot", "05_price_iqr_boxplot", "06_monthly_transaction_volume", "07_top_ten_countries", "08_hourly_transaction_activity"))),
    "cleaning": ("data/processed/cleaned_retail.csv", "data/rejected/quarantined_retail.csv", "reports/quality/cleaning_operations.json", "reports/quality/duplicate_policy_comparison.json"),
    "audit": ("reports/quality/cleaning_summary.json", "reports/quality/cleaning_log.csv", "reports/quality/cleaned_profile.json", "reports/quality/before_after_comparison.csv", "reports/quality/data_quality_report.md"),
    "database_load": ("reports/quality/database_load_summary.json", "reports/quality/database_reconciliation.json", "reports/quality/database_load_report.md"),
    "analysis": ("reports/analysis/analysis_summary.json", "reports/analysis/sql_findings.md", *tuple(f"reports/analysis/{name}" for name in OUTPUTS.values())),
    "visualization": ("reports/charts/visualization_manifest.json", "reports/analysis/executive_findings.md", "reports/analysis/executive_findings.pdf", *tuple(f"reports/charts/{base}.{ext}" for base in ("monthly_sales_performance", "top_10_product_performance", "product_sales_concentration") for ext in ("png", "svg"))),
}


@dataclass
class _Evidence:
    """Successful checks shared only within a single monitor request."""

    digests: dict[Path, str] = field(default_factory=dict)
    setup: dict[tuple[Settings, DatabaseSettings], dict] = field(default_factory=dict, repr=False)


_inspection: ContextVar[_Evidence | None] = ContextVar("inspection", default=None)


@contextmanager
def inspection() -> Iterator[None]:
    """Share digests only inside one locked read-only inspection and rehash at exit."""
    evidence = _Evidence()
    token = _inspection.set(evidence)
    try:
        yield
        for path, digest in evidence.digests.items():
            if _digest(path) != digest:
                raise ValueError("Artifacts changed during inspection")
    finally:
        _inspection.reset(token)


def sha256_file(path: Path) -> str:
    """Never reuse hashes across requests or during execution."""
    evidence = _inspection.get()
    if evidence is None:
        return _digest(path)
    if path not in evidence.digests:
        evidence.digests[path] = _digest(path)
    return evidence.digests[path]


def read_json(path: Path) -> dict[str, Any]:
    """Read a local report as a JSON object."""

    if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
        raise ValueError("Report link is unsupported")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError("Report is not an object")
    return value


def artifact_hashes(root: Path, names: tuple[str, ...]) -> dict[str, str]:
    """Return file identities; fail if an expected output is absent."""

    result = {}
    for name in names:
        path = root / name
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError("Required pipeline artifact is missing")
        result[name] = sha256_file(path)
    return result


def _source(settings: Settings) -> dict:
    root = settings.project_root
    metadata = read_json(root / "reports/quality/dataset_metadata.json")
    workbook_path = root / "data/raw" / WORKBOOK_NAME
    if workbook_path.is_symlink():
        raise ValueError("Source workbook symlink is unsupported")
    workbook = validate_workbook_file(workbook_path, settings.raw_dir, settings.max_input_file_size_bytes)
    csv_file = root / "data/raw" / CSV_NAME
    monitored = (
        os.getenv("DATAREFINE_ISOLATED_RUN")=="1"
        and re.fullmatch(r"datarefine-isolated-[a-f0-9]{8}", compose_identity()[0])
        and metadata.get("acquisition_method")=="monitored_snapshot"
        and metadata.get("generation")==root.name
        and metadata.get("conversion_status")=="not_applicable"
        and metadata.get("generated_csv_sha256")==os.getenv("DATAREFINE_CAPTURE_SHA256")
    )
    if ((not monitored and metadata.get("conversion_status") != "success")
            or metadata.get("original_filename") != WORKBOOK_NAME
            or metadata.get("generated_csv_filename") != CSV_NAME
            or tuple(metadata.get("column_names", ())) != EXPECTED_COLUMNS
            or workbook.stat().st_size != metadata.get("original_file_size_bytes")
            or sha256_file(workbook) != metadata.get("original_sha256")
            or not csv_file.is_file() or csv_file.is_symlink()
            or csv_file.stat().st_size != metadata.get("generated_csv_file_size_bytes")
            or sha256_file(csv_file) != metadata.get("generated_csv_sha256")):
        raise ValueError("Source metadata or checksum is inconsistent")
    return metadata


def _profile(settings: Settings) -> dict:
    root = settings.project_root
    metadata = _source(settings)
    profile = read_json(root / "reports/quality/quality_profile.json")
    if (profile.get("source_sha256") != metadata["generated_csv_sha256"]
            or profile.get("row_count") != metadata["combined_record_count"]
            or tuple(profile.get("column_names", ())) != EXPECTED_COLUMNS
            or not (root / "reports/quality/quality_profile.md").is_file()
            or not (root / "docs/DATA_QUALITY_ASSESSMENT.md").is_file()
            or len(list((root / "reports/charts/profiling").glob("*.png"))) < 8):
        raise ValueError("Raw quality profile is incomplete or stale")
    return profile


def _cleaning(settings: Settings) -> dict:
    root = settings.project_root
    metadata = _source(settings)
    cleaning = read_json(root / "reports/quality/cleaning_operations.json")
    processed = root / "data/processed/cleaned_retail.csv"
    rejected = root / "data/rejected/quarantined_retail.csv"
    if (cleaning.get("source_sha256") != metadata["generated_csv_sha256"]
            or cleaning.get("duplicate_policy") != "flag"
            or cleaning.get("cleaning_configuration") != {"duplicate_policy": "flag", "iqr_multiplier": 1.5}
            or cleaning.get("input_rows") != metadata["combined_record_count"]
            or not cleaning.get("cleaning_run_id")
            or not processed.is_file() or not rejected.is_file()
            or sha256_file(processed) != cleaning.get("processed_sha256")
            or sha256_file(rejected) != cleaning.get("rejected_sha256")):
        raise ValueError("Cleaning artifacts are incomplete or stale")
    return cleaning


def _audit(settings: Settings) -> dict:
    root = settings.project_root
    cleaning = _cleaning(settings)
    summary = read_json(root / "reports/quality/cleaning_summary.json")
    rows = summary.get("row_reconciliation", {})
    financial = summary.get("financial_reconciliation", {})
    if (summary.get("overall_audit_status") != "passed"
            or summary.get("cleaning_run_id") != cleaning["cleaning_run_id"]
            or any(summary.get(key) != cleaning.get(key) for key in ("source_sha256", "processed_sha256", "rejected_sha256", "duplicate_policy"))
            or rows.get("raw") != cleaning["input_rows"]
            or rows.get("retained") != cleaning["retained_rows"]
            or rows.get("removed") != cleaning["removed_rows"]
            or rows.get("quarantined") != cleaning["quarantined_rows"]
            or Decimal(financial.get("difference", "NaN")) != 0
            or not summary.get("audit_run_id")):
        raise ValueError("Independent cleaning audit is stale")
    artifact_hashes(root, OUTPUT_PATHS["audit"])
    return summary


def _database_setup(settings: Settings, database: DatabaseSettings) -> dict:
    docker = find_docker()
    verify_docker(docker, settings.project_root)
    verify_binding(docker, settings.project_root, database.port)
    _, container = compose_identity()
    health = _run(docker, ["inspect", "--format", "{{.State.Health.Status}}", container], settings.project_root)
    if health != "healthy":
        raise ValueError("PostgreSQL service is not healthy")
    return verify_database(database)


def _database_load(settings: Settings, database: DatabaseSettings) -> dict:
    root = settings.project_root
    audit = _audit(settings)
    report = read_json(root / "reports/quality/database_load_summary.json")
    if (report.get("outcome") not in {"loaded", "already_loaded"}
            or report.get("processed_sha256") != audit["processed_sha256"]
            or report.get("audit_run_id") != audit["audit_run_id"]
            or report.get("duplicate_policy") != "flag"
            or Decimal(report.get("financial_reconciliation", {}).get("difference", "NaN")) != 0):
        raise ValueError("Database load report is stale")
    with transaction(database, "analyst") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*), COALESCE(SUM(line_amount),0) FROM datarefine.transaction_items")
        count, signed = cursor.fetchone()
        cursor.execute(
            "SELECT COUNT(*) FROM datarefine.pipeline_runs WHERE run_id=%s AND status='completed' "
            "AND processed_checksum=%s AND audit_run_id=%s",
            (report["run_id"], audit["processed_sha256"], audit["audit_run_id"]),
        )
        completed = cursor.fetchone()[0]
    if (count != report.get("loaded_record_count") or completed != 1
            or Decimal(str(signed)) != Decimal(report["financial_reconciliation"]["database_signed_line_amount"])):
        raise ValueError("Database rows or financial totals changed")
    artifact_hashes(root, OUTPUT_PATHS["database_load"])
    return report


def _visualization(root: Path) -> dict:
    summary_path = root / "reports/analysis/analysis_summary.json"
    summary_sha = sha256_file(summary_path)
    summary = read_json(summary_path)
    manifest = read_json(root / "reports/charts/visualization_manifest.json")
    expected_charts = {"monthly_sales_performance", "top_10_product_performance", "product_sales_concentration"}
    expected_checks = {"analysis_csv_checksums", "audited_database_identity", "monetary_totals", "monthly_order", "concentration_non_decreasing", "pdf_one_page_a4", "image_formats_and_resolution"}
    if (manifest.get("currency") != CURRENCY
            or manifest.get("analysis_run_id") != summary_sha
            or manifest.get("database_loading_run_id") != summary.get("database_run_id")
            or manifest.get("processed_sha256") != summary.get("processed_sha256")
            or manifest.get("analytical_input_sha256") != summary.get("analytical_csv_sha256")
            or set(manifest.get("charts", {})) != expected_charts
            or not all(manifest.get("validation", {}).get(name) is True for name in expected_checks)):
        raise ValueError("Visualization manifest is stale")
    for base, chart in manifest["charts"].items():
        for extension in ("png", "svg"):
            if chart[extension] != f"{base}.{extension}":
                raise ValueError("Unexpected chart filename")
            path = root / "reports/charts" / chart[extension]
            if sha256_file(path) != chart[f"{extension}_sha256"]:
                raise ValueError("Chart checksum changed")
        with Image.open(root / "reports/charts" / chart["png"]) as image:
            if list(image.size) != chart["dimensions_px"] or any(abs(value - 300) > 1 for value in image.info.get("dpi", (0, 0))):
                raise ValueError("Chart image metadata changed")
    executive = manifest["executive_reports"]
    if executive["markdown"] != "executive_findings.md" or executive["pdf"] != "executive_findings.pdf":
        raise ValueError("Unexpected executive report filename")
    if (sha256_file(root / "reports/analysis" / executive["markdown"]) != executive["markdown_sha256"]
            or sha256_file(root / "reports/analysis" / executive["pdf"]) != executive["pdf_info"]["sha256"]):
        raise ValueError("Executive report checksum changed")
    raw = (root / "reports/analysis" / executive["pdf"]).read_bytes()
    size = executive["pdf_info"].get("page_size_points", ())
    if (len(re.findall(rb"/Type\s*/Page\b", raw)) != 1
            or executive["pdf_info"]["page_count"] != 1
            or len(size) != 2
            or abs(size[0] - 595.28) > 1
            or abs(size[1] - 841.89) > 1):
        raise ValueError("Executive PDF is not one A4 page")
    return manifest


def validate_stage(key: str, settings: Settings, database: DatabaseSettings | None = None) -> dict:
    """Validate one existing stage without mutating datasets or the database."""

    if key == "acquisition" or key == "raw_validation":
        return _source(settings)
    if key == "profiling":
        return _profile(settings)
    if key == "cleaning":
        return _cleaning(settings)
    if key == "audit":
        return _audit(settings)
    if key == "database_setup":
        db = database or load_database_settings()
        evidence = _inspection.get()
        if evidence is None:
            return _database_setup(settings, db)
        if (settings, db) not in evidence.setup:
            evidence.setup[settings, db] = _database_setup(settings, db)
        return evidence.setup[settings, db]
    if key == "database_load":
        return _database_load(settings, database or load_database_settings())
    if key == "analysis":
        from datarefine.analysis.visualization import load_validated_analysis

        analysis = load_validated_analysis(settings.project_root)
        if not (settings.project_root / "reports/analysis/sql_findings.md").is_file():
            raise ValueError("SQL findings report is missing")
        return analysis.summary
    if key == "visualization":
        return _visualization(settings.project_root)
    raise ValueError("Unknown pipeline stage")


def component_run_id(key: str, report: dict) -> str | None:
    """Extract the stage's existing component run ID, if one exists."""

    field = {
        "cleaning": "cleaning_run_id", "audit": "audit_run_id",
        "database_load": "run_id", "visualization": "visualization_run_id",
    }.get(key)
    if field:
        return report.get(field)
    if key == "analysis":
        return sha256_file(PROJECT_ROOT / "reports/analysis/analysis_summary.json")
    if key == "acquisition":
        return report.get("generated_csv_sha256")
    if key == "profiling":
        return sha256_file(PROJECT_ROOT / "reports/quality/quality_profile.json")
    return None


def fingerprint(key: str, settings: Settings) -> str:
    """Bind stage code, inputs, and approved configuration without storing secrets."""

    root = settings.project_root
    digest = hashlib.sha256()
    digest.update(key.encode())
    paths = CODE_PATHS.get(key, ())
    if key in {"profiling", "audit", "database_load", "analysis", "visualization"}:
        paths += ("src/datarefine/currency.py",)
    for name in paths:
        path = root / name
        files = sorted(path.glob("*.py")) if path.is_dir() and path.name != "analysis" else (
            sorted(path.glob("*.sql")) if path.is_dir() else [path]
        )
        for file in files:
            digest.update(str(file.relative_to(root)).encode())
            digest.update(bytes.fromhex(sha256_file(file)))
    for name in INPUT_PATHS.get(key, ()):
        path = root / name
        digest.update(name.encode())
        digest.update(bytes.fromhex(sha256_file(path)))
    if key in {"cleaning", "audit", "database_load"}:
        digest.update(hmac.digest(load_hmac_key(), b"DataRefine orchestration key identity", "sha256"))
    digest.update(b"duplicate_policy=flag;iqr_multiplier=1.5;min_sales_units=100")
    return digest.hexdigest()


def read_cache(root: Path) -> dict:
    """Read prior stage identities; an absent cache means no historical fingerprint."""

    path = root / "reports/pipeline" / CACHE_NAME
    if not path.is_file():
        return {}
    data = read_json(path)
    return data if data.get("version") == 1 else {}


def write_cache(root: Path, cache: dict) -> None:
    """Atomically publish non-sensitive stage fingerprints."""

    directory = root / "reports/pipeline"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / CACHE_NAME
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(cache, stream, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
