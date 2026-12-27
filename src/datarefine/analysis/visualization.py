"""Validate SQL outputs and render reproducible, privacy-safe business charts."""

import hashlib
import json
import math
import re
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter
from PIL import Image

from datarefine.analysis.query_runner import OUTPUTS, QUERIES, SCHEMAS
from datarefine.config import load_database_settings
from datarefine.database.connection import connect

NAVY = "#172B4D"
BLUE = "#3A6EA5"
RED = "#BB584C"
TEAL = "#217A72"
GRID = "#DFE5EA"
MUTED = "#56677A"
PAPER = "#FFFFFF"
MONEY_COLUMNS = {
    "gross_candidate_sales", "cancellation_value", "net_candidate_sales",
    "total_signed_transaction_amount", "average_order_value",
    "previous_gross_candidate_sales", "gross_absolute_change", "previous_net_candidate_sales",
    "net_absolute_change", "gross_contribution_pct", "customer_gross_contribution_pct",
    "gross_growth_pct", "net_growth_pct", "cancellation_to_sales_unit_pct",
    "cumulative_sales_amount", "individual_sales_contribution_pct",
    "cumulative_sales_contribution_pct", "average_customer_monetary",
}
COUNT_COLUMNS = {
    "qualifying_purchase_invoices", "distinct_purchasing_customers", "units_sold",
    "cancelled_units", "country_rank", "product_sales_rank", "qualifying_invoice_count",
    "customer_count", "first_rank", "last_rank", "qualifying_units_sold",
    "cancellation_candidate_units", "cancellation_candidate_invoices",
    "ambiguous_c_prefix_lines", "total_purchase_invoices", "products_to_50_pct",
    "products_to_80_pct", "products_to_90_pct", "min_recency_days",
    "max_recency_days",
}


class VisualizationError(RuntimeError):
    """Input or output validation failed without exposing sensitive values."""


def assert_output_directory(root: Path, directory: Path, kind: str) -> None:
    """Allow publication only to the project's fixed chart or analysis directory."""

    if (kind not in {"charts", "analysis"}
            or directory.resolve() != (root / "reports" / kind).resolve()
            or not directory.resolve().is_relative_to(root.resolve())):
        raise VisualizationError("Output directory is not approved")


@dataclass(frozen=True)
class ValidatedAnalysis:
    """Identity-bound analytical tables and summary."""

    summary: dict[str, Any]
    tables: dict[str, pd.DataFrame]
    analysis_run_id: str
    input_checksums: dict[str, str]


def sha256_file(path: Path) -> str:
    """Hash a file without loading it into memory."""

    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def exact(value: object) -> Decimal:
    """Parse a finite decimal without binary floating-point conversion."""

    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise VisualizationError("Analytical numeric value is invalid") from exc
    if not number.is_finite():
        raise VisualizationError("Analytical numeric value is not finite")
    return number


def _sum(frame: pd.DataFrame, column: str) -> Decimal:
    return sum((exact(value) for value in frame[column]), Decimal(0))


def _validate_table(name: str, frame: pd.DataFrame) -> None:
    """Check exact schema and cell types before any chart calculation."""

    if tuple(frame.columns) != SCHEMAS[name] or frame.empty:
        raise VisualizationError("Analytical CSV schema or row count is invalid")
    for column in frame.columns:
        if column in MONEY_COLUMNS:
            for value in frame[column]:
                if value != "":
                    exact(value)
        elif column in COUNT_COLUMNS:
            for value in frame[column]:
                if value != "" and not re.fullmatch(r"-?\d+", value):
                    raise VisualizationError("Analytical count value is invalid")
    if "customer_key" in frame.columns or "customer_id" in frame.columns:
        raise VisualizationError("Customer identifiers are not publishable")


def monthly_facts(frame: pd.DataFrame) -> dict[str, Any]:
    """Validate calendar order, partial periods, and select best complete month."""

    dates = pd.to_datetime(frame["month_start"], format="%Y-%m-%d", errors="coerce")
    if dates.isna().any() or dates.duplicated().any() or not dates.is_monotonic_increasing:
        raise VisualizationError("Monthly periods are missing or unordered")
    expected = pd.date_range(dates.iloc[0], dates.iloc[-1], freq="MS")
    if list(dates) != list(expected):
        raise VisualizationError("Monthly calendar has a gap")
    flags = frame["is_partial_month"].tolist()
    if any(value not in {"True", "False"} for value in flags):
        raise VisualizationError("Partial-month flag is invalid")
    if flags[0] != "True" or flags[-1] != "True" or any(value == "True" for value in flags[1:-1]):
        raise VisualizationError("Partial-month boundaries are inconsistent")
    complete = frame.loc[frame["is_partial_month"] == "False"]
    if complete.empty:
        raise VisualizationError("No complete reporting month is available")
    best = max(
        complete.to_dict("records"),
        key=lambda row: (exact(row["gross_candidate_sales"]), -pd.Timestamp(row["month_start"]).toordinal()),
    )
    for row in frame.to_dict("records"):
        if exact(row["gross_candidate_sales"]) - exact(row["cancellation_value"]) != exact(row["net_candidate_sales"]):
            raise VisualizationError("Monthly candidate sales do not reconcile")
    return {"best_complete_month": best["month_start"], "best_complete_gross": str(exact(best["gross_candidate_sales"]))}


def top_products(frame: pd.DataFrame, count: int = 10) -> pd.DataFrame:
    """Select deterministic gross leaders while preserving zero or negative net."""

    selected = frame.copy()
    selected["_gross"] = selected["gross_candidate_sales"].map(exact)
    selected = selected.sort_values(["_gross", "stock_code"], ascending=[False, True], kind="stable")
    if selected["stock_code"].duplicated().any():
        raise VisualizationError("Product stock codes are duplicated")
    if "product_sales_rank" in selected.columns:
        current_rank = 0
        previous_gross = None
        for row in selected.to_dict("records"):
            current_gross = exact(row["gross_candidate_sales"])
            if current_gross != previous_gross:
                current_rank += 1
            if int(row["product_sales_rank"]) != current_rank:
                raise VisualizationError("Product sales rank is inconsistent")
            previous_gross = current_gross
    for row in selected.to_dict("records"):
        if exact(row["gross_candidate_sales"]) - exact(row["cancellation_value"]) != exact(row["net_candidate_sales"]):
            raise VisualizationError("Product candidate sales do not reconcile")
    return selected.head(count).drop(columns="_gross")


def concentration_facts(frame: pd.DataFrame) -> dict[str, Any]:
    """Validate cumulative precision and independently locate sales thresholds."""

    ranks = [int(value) for value in frame["product_sales_rank"]]
    if ranks != list(range(1, len(frame) + 1)):
        raise VisualizationError("Product concentration ranks are inconsistent")
    gross = [exact(value) for value in frame["gross_candidate_sales"]]
    cumulative = [exact(value) for value in frame["cumulative_sales_amount"]]
    if any(value <= 0 for value in gross) or any(gross[i] < gross[i + 1] for i in range(len(gross) - 1)):
        raise VisualizationError("Product gross ordering is invalid")
    running = Decimal(0)
    for value, observed in zip(gross, cumulative, strict=True):
        running += value
        if observed != running:
            raise VisualizationError("Cumulative product amounts do not reconcile")
    if running == 0:
        raise VisualizationError("Product gross total is zero")
    pct = [exact(value) for value in frame["cumulative_sales_contribution_pct"]]
    if any(pct[i] > pct[i + 1] for i in range(len(pct) - 1)) or abs(pct[-1] - 100) > Decimal("0.000001"):
        raise VisualizationError("Cumulative contribution is invalid")
    thresholds = {}
    for threshold, column in ((50, "products_to_50_pct"), (80, "products_to_80_pct"), (90, "products_to_90_pct")):
        observed_rank = next(i for i, amount in enumerate(cumulative, 1) if amount * 100 >= running * threshold)
        if any(int(value) != observed_rank for value in frame[column]):
            raise VisualizationError("Product concentration threshold is inconsistent")
        thresholds[str(threshold)] = {"products": observed_rank, "product_pct": str(Decimal(observed_rank) * 100 / len(frame))}
    return {"product_count": len(frame), "gross": str(running), "thresholds": thresholds}


def load_validated_analysis(root: Path, verify_database: bool = True) -> ValidatedAnalysis:
    """Reject stale, altered, malformed, or nonreconciling analytical outputs."""

    reports = root / "reports" / "analysis"
    summary_path = reports / "analysis_summary.json"
    if not summary_path.is_file():
        raise VisualizationError("Analysis summary is missing")
    summary_bytes = summary_path.read_bytes()
    try:
        summary = json.loads(summary_bytes)
        expected_hashes = summary["analytical_csv_sha256"]
    except (ValueError, KeyError, TypeError) as exc:
        raise VisualizationError("Analysis summary is invalid") from exc
    if summary.get("validation_status") != "passed" or set(expected_hashes) != set(OUTPUTS.values()):
        raise VisualizationError("Analysis summary is incomplete")
    tables = {}
    actual_hashes = {}
    for name in QUERIES:
        filename = OUTPUTS[name]
        path = reports / filename
        if not path.is_file() or path.is_symlink():
            raise VisualizationError("Required analytical CSV is missing")
        actual_hashes[filename] = sha256_file(path)
        if actual_hashes[filename] != expected_hashes[filename]:
            raise VisualizationError("Analytical CSV checksum is stale")
        try:
            frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        except (OSError, UnicodeError, pd.errors.ParserError) as exc:
            raise VisualizationError("Analytical CSV cannot be read") from exc
        _validate_table(name, frame)
        tables[name] = frame
    loading = json.loads((root / "reports/quality/database_load_summary.json").read_text(encoding="utf-8"))
    audit = json.loads((root / "reports/quality/cleaning_summary.json").read_text(encoding="utf-8"))
    processed = root / "data/processed/cleaned_retail.csv"
    if not processed.is_file() or processed.is_symlink():
        raise VisualizationError("Processed dataset is unavailable")
    processed_hash = sha256_file(processed)
    if (
        summary.get("database_run_id") != loading.get("run_id")
        or summary.get("audit_run_id") != audit.get("audit_run_id")
        or summary.get("processed_sha256") != processed_hash
        or processed_hash != loading.get("processed_sha256")
        or processed_hash != audit.get("processed_sha256")
        or summary.get("database_rows") != loading.get("loaded_record_count")
        or summary.get("schema_version") != loading.get("schema_version")
        or loading.get("outcome") not in {"loaded", "already_loaded"}
        or audit.get("overall_audit_status") != "passed"
    ):
        raise VisualizationError("Analysis identity does not match audited load")
    monthly = tables[QUERIES[0]]
    country = tables[QUERIES[1]]
    product = tables[QUERIES[2]]
    customer = tables[QUERIES[3]]
    growth = tables[QUERIES[4]]
    rfm = tables[QUERIES[6]]
    concentration = tables[QUERIES[7]]
    monthly_info = monthly_facts(monthly)
    product_info = concentration_facts(concentration)
    top_products(product)
    bridge = summary["financial_bridge"]
    gross = exact(bridge["gross_candidate_sales"])
    cancel = exact(bridge["cancellation_value"])
    signed = exact(bridge["total_signed_transaction_amount"])
    if gross - cancel != exact(bridge["net_candidate_sales"]) or gross - cancel + exact(bridge["other_signed_amount"]) != signed:
        raise VisualizationError("Analysis financial bridge is inconsistent")
    if any(_sum(frame, "gross_candidate_sales") != gross for frame in (monthly, country, product, concentration)):
        raise VisualizationError("Analytical gross totals do not reconcile")
    if any(_sum(frame, "cancellation_value") != cancel for frame in (monthly, country, product)):
        raise VisualizationError("Analytical cancellation totals do not reconcile")
    if _sum(monthly, "total_signed_transaction_amount") != signed or exact(product_info["gross"]) != gross:
        raise VisualizationError("Analytical signed or product total is inconsistent")
    if sum(int(value) for value in rfm["customer_count"]) != summary["eligible_identifiable_customers"]:
        raise VisualizationError("RFM customer counts do not reconcile")
    if _sum(customer, "gross_candidate_sales") != exact(summary["identifiable_customer_gross"]):
        raise VisualizationError("Customer gross does not reconcile")
    if growth["month_start"].tolist() != monthly["month_start"].tolist() or growth["gross_candidate_sales"].tolist() != monthly["gross_candidate_sales"].tolist():
        raise VisualizationError("Growth series is inconsistent")
    if (summary["best_complete_month"]["month_start"] != monthly_info["best_complete_month"]
            or exact(summary["best_complete_month"]["gross_candidate_sales"]) != exact(monthly_info["best_complete_gross"])):
        raise VisualizationError("Best complete month is inconsistent")
    for threshold, entry in product_info["thresholds"].items():
        if summary["product_concentration_thresholds"][f"products_to_{threshold}_pct"] != entry["products"]:
            raise VisualizationError("Product concentration summary is inconsistent")
    if verify_database:
        database = load_database_settings()
        connection = connect(database, "analyst")
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute("SELECT COUNT(*), COALESCE(SUM(line_amount),0) FROM datarefine.transaction_items")
                count, amount = cursor.fetchone()
                cursor.execute(
                    "SELECT COUNT(*) FROM datarefine.pipeline_runs WHERE run_id=%s AND status='completed' "
                    "AND processed_checksum=%s AND audit_run_id=%s",
                    (summary["database_run_id"], processed_hash, summary["audit_run_id"]),
                )
                completed = cursor.fetchone()[0]
                cursor.execute("SELECT has_table_privilege(current_user,'datarefine.transaction_items','INSERT')")
                analyst_can_write = cursor.fetchone()[0]
            connection.commit()
        finally:
            connection.close()
        if count != summary["database_rows"] or exact(amount) != signed or completed != 1 or analyst_can_write:
            raise VisualizationError("Database no longer matches analysis")
    return ValidatedAnalysis(summary, tables, hashlib.sha256(summary_bytes).hexdigest(), actual_hashes)


def _style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "axes.titlesize": 17,
        "axes.labelsize": 10, "text.color": NAVY, "axes.labelcolor": NAVY,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID,
        "figure.facecolor": PAPER, "axes.facecolor": PAPER,
        "svg.fonttype": "none", "svg.hashsalt": "datarefine-phase6",
    })


def _money_tick(value: float, _position: float) -> str:
    if abs(value) >= 1_000_000:
        return f"£{value / 1_000_000:.1f}M"
    return f"£{value / 1_000:.0f}k" if abs(value) >= 1_000 else f"£{value:.0f}"


def _save(fig: plt.Figure, basename: str, directory: Path) -> dict[str, Any]:
    """Save one figure twice, verify format, and always close it."""

    try:
        png = directory / f"{basename}.png"
        svg = directory / f"{basename}.svg"
        fig.savefig(png, dpi=300, facecolor=PAPER, metadata={"Software": "DataRefine"})
        fig.savefig(svg, facecolor=PAPER, metadata={"Date": None, "Creator": "DataRefine"})
        with Image.open(png) as image:
            dimensions = list(image.size)
            resolution = image.info.get("dpi", (0, 0))
            image.verify()
        if any(abs(value - 300) > 1 for value in resolution) or not svg.read_text(encoding="utf-8").lstrip().startswith("<?xml"):
            raise VisualizationError("Rendered chart format is invalid")
        return {
            "png": png.name, "svg": svg.name,
            "png_sha256": sha256_file(png), "svg_sha256": sha256_file(svg),
            "dimensions_px": dimensions, "png_dpi": [round(value) for value in resolution],
        }
    finally:
        plt.close(fig)


def monthly_chart(frame: pd.DataFrame, directory: Path) -> dict[str, Any]:
    """Render candidate gross, cancellation, and net through time."""

    started = time.perf_counter()
    facts = monthly_facts(frame)
    _style()
    dates = pd.to_datetime(frame["month_start"])
    fig, ax = plt.subplots(figsize=(12, 6.2))
    fig.subplots_adjust(top=0.77, bottom=0.22, left=0.09, right=0.97)
    for column, label, color in (
        ("gross_candidate_sales", "Gross candidate sales", BLUE),
        ("cancellation_value", "Cancellation value", RED),
        ("net_candidate_sales", "Net candidate sales", TEAL),
    ):
        ax.plot(dates, frame[column].map(float), label=label, color=color, linewidth=2.4, marker="o", markersize=3.3)
    for date, partial in zip(dates, frame["is_partial_month"], strict=True):
        if partial == "True":
            ax.axvspan(date - pd.Timedelta(days=14), date + pd.Timedelta(days=14), color="#EEF1F4", zorder=0)
            ax.axvline(date, color=MUTED, linestyle=":", linewidth=1)
    best_date = pd.Timestamp(facts["best_complete_month"])
    best_gross = float(facts["best_complete_gross"])
    ax.annotate(
        f"Highest complete month\n{best_date:%b %Y}: {_money_tick(best_gross, 0)}",
        xy=(best_date, best_gross), xytext=(-105, 37), textcoords="offset points",
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 1},
        fontsize=9, color=NAVY, bbox={"boxstyle": "round,pad=.35", "fc": "white", "ec": GRID},
    )
    ax.set_ylim(bottom=0)
    ax.set_xlim(dates.iloc[0] - pd.Timedelta(days=20), dates.iloc[-1] + pd.Timedelta(days=20))
    ax.yaxis.set_major_formatter(FuncFormatter(_money_tick))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    ax.tick_params(axis="x", rotation=45)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_ylabel("Amount (GBP)")
    fig.text(0.09, 0.92, "Monthly candidate sales performance", fontsize=18, fontweight="bold", color=NAVY)
    fig.text(0.09, 0.865, f"Gross, observed cancellation value, and net candidate sales | {dates.iloc[0]:%b %Y}–{dates.iloc[-1]:%b %Y}", fontsize=10, color=MUTED)
    ax.legend(loc="upper left", bbox_to_anchor=(0, 1.16), ncol=3, frameon=False)
    fig.text(0.09, 0.045, "Shaded edge months are partial. Cancellation candidates are not matched to original purchases; values are not audited revenue.", fontsize=8.8, color=MUTED)
    result = _save(fig, "monthly_sales_performance", directory)
    return {"description": "Monthly gross, cancellation, and net candidate sales", "facts": facts, "duration_seconds": round(time.perf_counter() - started, 3), **result}


def product_chart(frame: pd.DataFrame, directory: Path) -> dict[str, Any]:
    """Compare gross and net values for the deterministic top ten products."""

    started = time.perf_counter()
    leaders = top_products(frame)
    _style()
    labels = []
    for row in leaders.to_dict("records"):
        description = row["reference_description"].strip()
        if description:
            description = description[:28] + ("…" if len(description) > 28 else "")
            labels.append(f"{row['stock_code']} | {description}")
        else:
            labels.append(f"{row['stock_code']} | description unavailable")
    gross = np.array([float(exact(value)) for value in leaders["gross_candidate_sales"]])
    net = np.array([float(exact(value)) for value in leaders["net_candidate_sales"]])
    y = np.arange(len(leaders))
    fig, ax = plt.subplots(figsize=(12, 7.2))
    fig.subplots_adjust(top=0.83, bottom=0.13, left=0.34, right=0.96)
    ax.barh(y - 0.19, gross, height=0.34, color=BLUE, label="Gross candidate sales")
    ax.barh(y + 0.19, net, height=0.34, color=TEAL, label="Net candidate sales")
    for index, (g, n) in enumerate(zip(gross, net, strict=True)):
        if math.isclose(n, 0, abs_tol=1e-10):
            ax.plot(0, index + 0.19, marker="D", color=TEAL, markersize=5)
            ax.annotate("net £0", (0, index + 0.19), xytext=(7, 0), textcoords="offset points", va="center", fontsize=8, color=TEAL)
        if g > 0 and (g - n) / g >= 0.5:
            ax.annotate("large cancellation gap", (g, index - 0.19), xytext=(-5, -11), textcoords="offset points", ha="right", fontsize=7.5, color=RED)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.axvline(0, color=NAVY, linewidth=1)
    ax.set_xlim(min(0, net.min() * 1.12), gross.max() * 1.18)
    ax.xaxis.set_major_formatter(FuncFormatter(_money_tick))
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_xlabel("Amount (GBP)")
    fig.text(0.09, 0.94, "Top 10 products by gross candidate sales", fontsize=18, fontweight="bold", color=NAVY)
    fig.text(0.09, 0.89, "Grouped bars retain cancellations and unusual net outcomes", fontsize=10, color=MUTED)
    ax.legend(loc="upper left", bbox_to_anchor=(0, 1.075), ncol=2, frameon=False)
    fig.text(0.09, 0.035, "Product identity is the stock code. Blank reference descriptions remain blank in the data; candidate values are not audited revenue.", fontsize=8.7, color=MUTED)
    result = _save(fig, "top_10_product_performance", directory)
    return {"description": "Gross versus net candidate sales for ten leading stock codes", "stock_codes": leaders["stock_code"].tolist(), "duration_seconds": round(time.perf_counter() - started, 3), **result}


def concentration_chart(frame: pd.DataFrame, directory: Path) -> dict[str, Any]:
    """Render observed cumulative gross contribution and threshold markers."""

    started = time.perf_counter()
    facts = concentration_facts(frame)
    _style()
    n = facts["product_count"]
    x = np.arange(1, n + 1) / n * 100
    y = frame["cumulative_sales_contribution_pct"].map(float).to_numpy()
    fig, ax = plt.subplots(figsize=(9.5, 6.8))
    fig.subplots_adjust(top=0.80, bottom=0.19, left=0.12, right=0.95)
    ax.plot(x, y, color=BLUE, linewidth=2.7, label="Observed cumulative gross")
    ax.plot([0, 100], [0, 100], color=MUTED, linestyle="--", linewidth=1, label="Equal contribution")
    for threshold, offset in ((50, (10, -27)), (80, (9, -26)), (90, (9, -31))):
        entry = facts["thresholds"][str(threshold)]
        px = float(entry["product_pct"])
        py = y[entry["products"] - 1]
        ax.plot(px, py, marker="o", color=TEAL, markersize=6)
        ax.annotate(f"{threshold}% sales\n{entry['products']:,} products ({px:.1f}%)", (px, py),
                    xytext=offset, textcoords="offset points", fontsize=8.5,
                    color=NAVY, bbox={"boxstyle": "round,pad=.3", "fc": "white", "ec": GRID})
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 105)
    ax.set_xlabel("Cumulative share of products (%)")
    ax.set_ylabel("Cumulative share of gross candidate sales (%)")
    ax.grid(color=GRID, linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower right", frameon=False)
    fig.text(0.12, 0.93, "Product sales concentration", fontsize=18, fontweight="bold", color=NAVY)
    fig.text(0.12, 0.875, f"{n:,} products with qualifying sales | ranked by gross candidate sales", fontsize=10, color=MUTED)
    fig.text(0.12, 0.045, "Share of gross candidate sales in GBP (£) by observed stock-code rank. No 80/20 rule is assumed.", fontsize=8.7, color=MUTED)
    result = _save(fig, "product_sales_concentration", directory)
    return {"description": "Pareto-style cumulative gross candidate sales contribution", "facts": facts, "duration_seconds": round(time.perf_counter() - started, 3), **result}
