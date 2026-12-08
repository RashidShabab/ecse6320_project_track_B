#!/usr/bin/env python3
"""hist: gshare conditional MPKI vs. history length.

Usage: python3 analysis/plot_hist.py   (reads results/processed/hist.csv)
"""
from plotstyle import *  # noqa: F401,F403  (plt, math, style constants and helpers)


def plot_hist(rows):
    wls = [w for w in ["correlated", "bfs", "sort", "interp", "biased", "pattern8", "pattern16"]
           if any(r["workload"] == w for r in rows)]
    hs = sorted({knob(r, "h") for r in rows})   # tested lengths, shown evenly spaced
    lines_by_workload(rows, lambda r: hs.index(knob(r, "h")), "cond_mpki", ["gshare"], wls,
                      "hist_mpki", "gshare (2,048 counters): conditional MPKI vs. history length (default 11 bits)",
                      "history bits (tested values)", "MPKI", logx=False,
                      xticks=list(range(len(hs))), xticklabels=[str(h) for h in hs])


if __name__ == "__main__":
    rows = load("hist")
    if rows is None:
        raise SystemExit("no results/processed/hist.csv: run analysis/parse_stats.py hist")
    print(f"hist: {len(rows)} runs")
    plot_hist(rows)
