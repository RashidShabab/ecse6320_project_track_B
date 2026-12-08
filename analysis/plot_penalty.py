#!/usr/bin/env python3
"""penalty: IPC vs. extra front-end cycles and ROB size, bimodal vs. TAGE-SC-L.

Usage: python3 analysis/plot_penalty.py   (reads results/processed/penalty.csv)
"""
from plotstyle import *  # noqa: F401,F403  (plt, math, style constants and helpers)


def plot_penalty(rows):
    wls = [w for w in ["random", "correlated", "sort", "bfs", "interp", "biased", "pattern16",
                       "ptrchase"] if any(r["workload"] == w for r in rows)]
    for k, label, name in (("d", "extra front-end cycles", "penalty_depth"),
                           ("rob", "ROB entries", "penalty_rob")):
        sub = [r for r in rows if knob(r, k) is not None]
        if sub:
            lines_by_workload(sub, lambda r, k=k: knob(r, k),
                              "ipc", ["bimodal", "tagescl64"], wls, name,
                              f"IPC vs. {label}", label, "IPC", logx=(k == "rob"),
                              xticks=sorted({knob(r, k) for r in sub}))


if __name__ == "__main__":
    rows = load("penalty")
    if rows is None:
        raise SystemExit("no results/processed/penalty.csv: run analysis/parse_stats.py penalty")
    print(f"penalty: {len(rows)} runs")
    plot_penalty(rows)
