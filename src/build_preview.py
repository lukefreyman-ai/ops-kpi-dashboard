"""Render docs/dashboard_preview.png: the same six views the Tableau workbook is
built from, drawn straight out of results/ so the image cannot disagree with the
numbers in the README.

    python src/build_preview.py
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUT = ROOT / "docs" / "dashboard_preview.png"

INK, MUTED, GRID = "#17181a", "#6b6f76", "#e6e7ea"
BLUE, RED, GREY = "#2f6fdb", "#b4453c", "#b9c6dd"

plt.rcParams.update({
    "font.size": 8, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
    "axes.titlesize": 9, "axes.titleweight": "600", "axes.titlecolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True,
    "grid.color": "#f1f2f4", "grid.linewidth": 0.8, "figure.facecolor": "white",
    "axes.spines.top": False, "axes.spines.right": False,
})


def main() -> int:
    if not (RESULTS / "metrics.json").exists():
        print("run src/build_kpis.py first", file=sys.stderr)
        return 1
    m = json.loads((RESULTS / "metrics.json").read_text())
    by_month = pd.read_csv(RESULTS / "by_month.csv", parse_dates=["created_month"])
    by_type = pd.read_csv(RESULTS / "by_complaint_type.csv")
    bl = pd.read_csv(RESULTS / "backlog_daily.csv", parse_dates=["date"])
    aging = pd.read_csv(RESULTS / "backlog_aging.csv")
    pareto = pd.read_csv(RESULTS / "breach_pareto.csv")
    borough = pd.read_csv(RESULTS / "by_borough.csv")

    fig, axes = plt.subplots(3, 2, figsize=(11.5, 11))
    fig.suptitle(
        f"NYC Sanitation 311 service desk — {m['requests']:,} requests, "
        f"{m['measurement_window'][0]} to {m['measurement_window'][1]}",
        x=0.012, ha="left", fontsize=12, fontweight="600", color=INK)
    fig.text(0.012, 0.955,
             f"SLA target is the prior year's median close time per complaint type, "
             f"so 50 percent means performance matched last year. "
             f"Source: NYC Open Data erm2-nwe9.",
             ha="left", fontsize=8, color=MUTED)

    # 1. SLA by month
    ax = axes[0][0]
    ax.plot(by_month.created_month, by_month.sla_met_pct, marker="o", ms=3,
            color=BLUE, lw=1.6, label="met last year's median")
    ax.plot(by_month.created_month, by_month.met_72h_pct, marker="o", ms=3,
            color=GREY, lw=1.6, label="closed within 3 days")
    ax.axhline(50, color=RED, lw=0.9, ls="--")
    ax.set_title("SLA attainment by month created")
    ax.set_ylabel("percent of requests")
    ax.set_ylim(0, 100)
    ax.legend(frameon=False, fontsize=7, loc="lower right")
    ax.tick_params(axis="x", rotation=45)

    # 2. backlog
    ax = axes[0][1]
    ax.fill_between(bl.date, bl.open_requests, color=BLUE, alpha=0.12)
    ax.plot(bl.date, bl.open_requests, color=BLUE, lw=1.3)
    peak = bl.loc[bl.open_requests.idxmax()]
    ax.annotate(f"peak {int(peak.open_requests):,}\n{peak.date:%b %d}",
                xy=(peak.date, peak.open_requests), xytext=(12, -6),
                textcoords="offset points", fontsize=7, color=RED)
    ax.set_title("Open requests, end of each day")
    ax.set_ylabel("requests open")
    ax.tick_params(axis="x", rotation=45)

    # 3. SLA by complaint type
    ax = axes[1][0]
    t = by_type.head(10).sort_values("sla_met_pct")
    ax.barh(t.complaint_type, t.sla_met_pct, color=BLUE, height=0.62)
    ax.axvline(50, color=RED, lw=0.9, ls="--")
    for y, (v, n) in enumerate(zip(t.sla_met_pct, t.requests)):
        ax.text(v + 1, y, f"{v:.0f}%  ({n:,})", va="center", fontsize=7, color=MUTED)
    ax.set_title("SLA attainment by complaint type, ten largest")
    ax.set_xlim(0, 100)
    ax.set_xlabel("percent meeting target")
    ax.grid(axis="y", visible=False)

    # 4. repeat rate
    ax = axes[1][1]
    t = by_type.head(10).sort_values("repeat_pct")
    ax.barh(t.complaint_type, t.repeat_pct, color=RED, height=0.62)
    ax.axvline(m["repeat_rate_pct"], color=INK, lw=0.9, ls="--")
    for y, v in enumerate(t.repeat_pct):
        ax.text(v + 0.6, y, f"{v:.0f}%", va="center", fontsize=7, color=MUTED)
    ax.set_title(f"Repeat rate within 30 days (overall {m['repeat_rate_pct']}%)")
    ax.set_xlabel("percent of closed requests followed by another at the same spot")
    ax.grid(axis="y", visible=False)

    # 5. breach pareto
    ax = axes[2][0]
    p = pareto.head(10)
    lbl = [f"{r.complaint_type[:22]} · {r.borough.title()[:9]}" for r in p.itertuples()]
    ax.bar(range(len(p)), p.breaches, color=BLUE, width=0.66)
    ax.set_xticks(range(len(p)))
    ax.set_xticklabels(lbl, rotation=45, ha="right", fontsize=6.5)
    ax.set_ylabel("breaches")
    ax2 = ax.twinx()
    ax2.plot(range(len(p)), p.cum_pct_of_breaches, color=RED, marker="o", ms=3, lw=1.3)
    ax2.set_ylim(0, 100)
    ax2.set_ylabel("cumulative percent of all breaches", color=RED, fontsize=7)
    ax2.grid(False)
    ax.set_title(f"Where breaches come from: {m['pairs_for_half_of_breaches']} of "
                 f"{m['breach_pairs_total']} pairs are half of them")
    ax.grid(axis="x", visible=False)

    # 6. aging of what is open
    ax = axes[2][1]
    ax.bar(aging.bucket, aging.open_requests, color=GREY, width=0.62)
    for x, (v, p_) in enumerate(zip(aging.open_requests, aging.pct_of_open)):
        ax.text(x, v + 20, f"{int(v):,}\n{p_}%", ha="center", fontsize=7, color=MUTED)
    ax.set_title(f"Age of the {m['open_at_as_of']:,} requests still open at "
                 f"{m['as_of']}")
    ax.set_ylabel("requests open")
    ax.set_ylim(0, aging.open_requests.max() * 1.25)
    ax.grid(axis="x", visible=False)

    fig.tight_layout(rect=(0, 0, 1, 0.945))
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, dpi=150)
    print(f"wrote {OUT.relative_to(ROOT)}")
    print(f"boroughs: {borough.borough.tolist()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
