"""Exploratory charts rendered from aggregate profiling results only."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

from datarefine.currency import sterling

plt.switch_backend("Agg")


CHART_FILENAMES = (
    "01_missing_value_percentages.png",
    "02_quantity_distribution.png",
    "03_price_distribution.png",
    "04_quantity_iqr_boxplot.png",
    "05_price_iqr_boxplot.png",
    "06_monthly_transaction_volume.png",
    "07_top_ten_countries.png",
    "08_hourly_transaction_activity.png",
)


def _save(fig: plt.Figure, path: Path) -> None:
    """Save a chart and release its memory."""

    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _distribution(profile: dict[str, object], column: str, path: Path) -> None:
    """Show every numeric observation on a signed logarithmic axis."""

    numeric = profile["extended"]["numeric_descriptive"][column]
    hist = numeric["signed_log1p_histogram"]
    edges = np.array(hist["edges"])
    counts = np.array(hist["counts"])
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.bar(edges[:-1], counts, width=np.diff(edges), align="edge", color="#2563a6")
    ax.set_yscale("log")
    label = "Unit price (GBP, £)" if column == "Price" else column
    ax.set_title(f"{label} distribution across all valid rows")
    ax.set_xlabel("Signed ln(1 + |price in GBP|)" if column == "Price" else "Signed ln(1 + absolute value)")
    display = sterling if column == "Price" else lambda x: f"{x:g}"
    ax.set_ylabel("Transaction rows (log scale)")
    ax.axvline(0, color="#b54737", linewidth=1)
    ax.text(
        0.99,
        0.97,
        f"n={numeric['valid_count']:,}; min={display(numeric['minimum'])}; max={display(numeric['maximum'])}",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=9,
    )
    _save(fig, path)


def _boxplot(profile: dict[str, object], column: str, path: Path) -> None:
    """Display IQR box and inlier whiskers, annotating all outliers."""

    numeric = profile["extended"]["numeric_descriptive"][column]
    stats = {
        "label": column,
        "med": numeric["median"],
        "q1": numeric["quartiles"]["q1"],
        "q3": numeric["quartiles"]["q3"],
        "whislo": numeric["lower_whisker"],
        "whishi": numeric["upper_whisker"],
        "fliers": [],
    }
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bxp([stats], orientation="horizontal", showfliers=False, patch_artist=True,
           boxprops={"facecolor": "#89b4d9", "edgecolor": "#25557f"},
           medianprops={"color": "#b54737", "linewidth": 2})
    ax.set_title(f"{column} IQR boxplot")
    ax.set_xlabel("Unit price (GBP, £)" if column == "Price" else column)
    ax.text(
        0.99,
        0.96,
        f"{numeric['iqr_outlier_count']:,} outliers counted; individual points not displayed",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=9,
    )
    _save(fig, path)


def generate_profiling_charts(profile: dict[str, object], output_dir: Path) -> list[Path]:
    """Create eight consistent, privacy-safe charts from aggregate measures."""

    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette="deep")
    plt.rcParams.update({"axes.titlesize": 13, "axes.labelsize": 10, "figure.dpi": 120})
    paths = [output_dir / name for name in CHART_FILENAMES]
    row_count = profile["row_count"]

    columns = profile["column_names"]
    percentages = [100 * profile["blank_cells_per_column"][name] / row_count for name in columns]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.barh(columns[::-1], percentages[::-1], color="#2563a6")
    ax.set_title("Blank CSV fields by column")
    ax.set_xlabel("Percent of all transaction rows")
    ax.set_xlim(0, max(percentages) * 1.15 if max(percentages) else 1)
    _save(fig, paths[0])

    _distribution(profile, "Quantity", paths[1])
    _distribution(profile, "Price", paths[2])
    _boxplot(profile, "Quantity", paths[3])
    _boxplot(profile, "Price", paths[4])

    monthly = profile["extended"]["date_analysis"]["monthly_row_counts"]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    months = list(monthly)
    ax.plot(months, list(monthly.values()), color="#2563a6", marker="o", markersize=3)
    ax.set_xticks(months[::3])
    ax.tick_params(axis="x", rotation=45)
    ax.set_title("Monthly transaction line volume")
    ax.set_xlabel("Invoice calendar month")
    ax.set_ylabel("Transaction rows")
    ax.text(
        0.99, 0.96,
        f"Final month ends {profile['invoice_date']['latest'][:10]} (partial)",
        transform=ax.transAxes, ha="right", va="top", fontsize=9,
    )
    _save(fig, paths[5])

    countries = profile["extended"]["business_integrity"]["top_countries_by_row_count"]
    fig, ax = plt.subplots(figsize=(9, 5.2))
    ax.barh(
        [item["country"] for item in countries][::-1],
        [item["rows"] for item in countries][::-1],
        color="#2563a6",
    )
    ax.set_title("Top ten countries by transaction rows")
    ax.set_xscale("log")
    ax.set_xlabel("Transaction rows (log scale)")
    _save(fig, paths[6])

    hourly = profile["extended"]["date_analysis"]["hourly_row_counts"]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.bar([int(hour) for hour in hourly], list(hourly.values()), color="#2563a6")
    ax.set_xticks(range(0, 24, 2))
    ax.set_title("Transaction activity by invoice hour")
    ax.set_xlabel("Hour (source timezone unspecified)")
    ax.set_ylabel("Transaction rows")
    _save(fig, paths[7])
    return paths
