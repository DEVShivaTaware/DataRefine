"""Render memory trends from a completed local GUI benchmark."""

import re
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

from datarefine.config import PROJECT_ROOT
from datarefine.pipeline_publication import checked

matplotlib.use("Agg")
import matplotlib.pyplot as plt

MIB = 1024**2


def load(name: str) -> pd.DataFrame:
    """Only accept bounded, complete benchmark logs in the approved directory."""
    if not re.fullmatch(r"gui-memory-[0-9]{19}\.csv", name):
        raise ValueError("Expected a benchmark CSV filename")
    path = checked(PROJECT_ROOT, "logs/" + name)
    with path.open("rb") as stream:
        if not path.is_file() or path.stat().st_size > 4_000_000:
            raise ValueError("Unsupported benchmark file")
        frame = pd.read_csv(stream)
    keys = [
        "seconds",
        "rss",
        "private",
        "tree",
        "children",
        "child_private",
        "python",
        "workers",
        "live_models",
        "plots",
    ]
    if (
        frame.empty
        or frame.phase.iloc[-1] != "shutdown"
        or not frame.seconds.is_monotonic_increasing
        or not np.isfinite(frame[keys].to_numpy(dtype=float)).all()
        or (frame[keys] < 0).any().any()
    ):
        raise ValueError("Invalid or incomplete measurements")
    active = frame.loc[
        ~frame.phase.isin(["warmup", "warmup-settled", "shutdown"])
    ].copy()
    active["minutes"] = (active.seconds - active.seconds.iloc[0]) / 60
    if active.minutes.iloc[-1] < 30 or len(active[active.phase == "changed"]) < 100:
        raise ValueError("Incomplete soak")
    return active


def plot(name: str) -> Path:
    """Keep working sets, private commit and Python tracing visually separate."""
    df = load(name)
    target = checked(PROJECT_ROOT, "logs/" + Path(name).stem + ".png")
    ink = "#172740"
    blue = "#3656ba"
    teal = "#037c74"
    purple = "#7e42ad"
    fig, axes = plt.subplots(3, 1, figsize=(13, 9), sharex=True)
    fig.subplots_adjust(top=0.84, bottom=0.13, hspace=0.45, left=0.09, right=0.96)
    fig.text(
        0.09,
        0.935,
        "DataRefine    /    GUI stability",
        fontsize=21,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.09,
        0.89,
        f"{df.minutes.iloc[-1]:.1f} minutes after warm-up    •    {len(df):,} samples    •    Windows    /    Qt Quick",
        fontsize=12,
        color=ink,
    )
    for ax, title, series in zip(
        axes,
        [
            "Working set  /  MiB",
            "Private memory  /  MiB",
            "Traced Python allocations  /  MiB",
        ],
        [
            [
                ("tree", "Process tree", blue),
                ("rss", "Parent", teal),
                ("children", "Children", purple),
            ],
            [("private", "Parent", teal), ("child_private", "Children", purple)],
            [("python", "Live traced allocations", blue)],
        ],
        strict=True,
    ):
        ax.set_title(title, loc="left", fontsize=12, color=ink, pad=11, weight="bold")
        for key, label, color in series:
            ax.plot(df.minutes, df[key] / MIB, color=color, lw=1.7, label=label)
        ax.legend(
            loc="lower right", bbox_to_anchor=(1, 1), frameon=False, ncol=3, fontsize=10
        )
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, labelcolor=ink, pad=5)
        ax.grid(axis="y", color="#dce4ef")
        ax.set_xlim(0, df.minutes.iloc[-1])
        ax.set_ylim(bottom=0)
        for phase in ("business", "full", "animated", "changed", "endurance"):
            times = df.loc[df.phase == phase, "minutes"]
            if len(times):
                ax.axvline(times.iloc[0], color="#9baec7", ls=":", lw=0.9)
                if ax == axes[0]:
                    ax.text(
                        times.iloc[0],
                        0.035,
                        " " + phase,
                        rotation=90,
                        transform=ax.get_xaxis_transform(),
                        fontsize=8,
                        bbox={
                            "facecolor": "white",
                            "edgecolor": "none",
                            "alpha": 0.88,
                            "pad": 1,
                        },
                        color="#425671",
                        va="bottom",
                    )
    axes[-1].set_xlabel("Elapsed minutes", color=ink, labelpad=8)
    fig.text(
        0.09,
        0.035,
        "Working sets can double-count shared pages. Python tracing excludes native Qt allocations. Samples follow completed actions.",
        fontsize=10,
        color=ink,
    )
    try:
        with target.open("xb") as stream:
            fig.savefig(stream, format="png", dpi=150)
    finally:
        plt.close(fig)
    return target


if __name__ == "__main__":
    print(plot(sys.argv[1]).name)
