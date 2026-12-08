#!/usr/bin/env python3
"""compare: conditional MPKI heatmap of the gem5 predictors at default sizes.

Usage: python3 analysis/plot_compare.py   (reads results/processed/compare.csv)
"""
from plotstyle import *  # noqa: F401,F403  (plt, math, style constants and helpers)


def plot_compare(rows):
    preds = ["bimodal", "gshare", "tournament", "bimode", "mpp8", "tage", "ltage",
             "tagescl8", "tagescl64"]
    wls = [w for w in ["sorted", "random", "biased", "correlated", "pattern4", "pattern8",
                       "pattern16", "pattern32", "pattern64", "interp", "sort", "bfs",
                       "ptrchase"] if any(r["workload"] == w for r in rows)]
    v = {(r["bp"], r["workload"]): r["cond_mpki"] for r in rows}
    preds = [p for p in preds if any(k[0] == p for k in v)]
    data = [[v.get((p, w), float("nan")) for w in wls] for p in preds]
    fig, ax = plt.subplots(figsize=(10, 4.2))
    # sequential single hue, log-compressed so 0.3 and 130 MPKI both read
    im = ax.imshow([[math.log10(x + 0.1) for x in row] for row in data], cmap="Blues",
                   aspect="auto", vmin=-1, vmax=math.log10(200))
    for i, row in enumerate(data):
        for j, x in enumerate(row):
            dark = math.log10(x + 0.1) > 1.2
            ax.text(j, i, f"{x:.1f}" if x < 100 else f"{x:.0f}", ha="center", va="center",
                    fontsize=7.5, color="white" if dark else INK)
    ax.set_xticks(range(len(wls)), wls, rotation=35, ha="right")
    bits = {r["bp"]: r["storage_bits"] for r in rows}
    ax.set_yticks(range(len(preds)), [
        f"{p} ({bits[p] / 8192:.1f} KB)" if isinstance(bits.get(p), float) else f"{p} (n/a)"
        for p in preds])
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    finish(fig, "compare_cond_mpki", "Conditional-branch MPKI, gem5 predictors at default sizes "
           "(storage in brackets: not storage-matched)")


if __name__ == "__main__":
    rows = load("compare")
    if rows is None:
        raise SystemExit("no results/processed/compare.csv: run analysis/parse_stats.py compare")
    print(f"compare: {len(rows)} runs")
    plot_compare(rows)
