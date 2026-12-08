#!/usr/bin/env python3
"""size: predictors vs. storage (per workload and summary).

Usage: python3 analysis/plot_size.py   (reads results/processed/size.csv)
"""
from plotstyle import *  # noqa: F401,F403  (plt, math, style constants and helpers)


def plot_size(rows):
    keys = ["bimodal", "gshare", "tournament", "bimode"]
    lines_by_workload(rows, kbits, "cond_mpki", keys, KEY_WL, "size_mpki",
                      "Conditional MPKI vs. predictor storage", "storage (Kbit)", "MPKI",
                      msizes=SIZE_MARKERS)
    plot_size_summary(rows, keys)


def plot_size_summary(rows, keys):
    """Mean MPKI and geomean IPC over all workloads vs. storage, one line per predictor."""
    wls = [w for w in ALL_WL if any(r["workload"] == w for r in rows)]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4))
    handles = {}
    print("\n  size summary (storage KB: mean cond MPKI / geomean IPC)")
    for i, key in enumerate(keys):
        c, m, label = STYLE[key]
        by_e = {}
        for r in rows:
            if series_key(r) == key:
                by_e.setdefault(knob(r, "e"), []).append(r)
        pts = []
        for e in sorted(by_e):
            rs = [r for r in by_e[e] if r["workload"] in wls]
            if len(rs) != len(wls):
                continue
            pts.append((rs[0]["storage_bits"] / 1024,
                        sum(r["cond_mpki"] for r in rs) / len(rs),
                        math.prod(r["ipc"] for r in rs) ** (1 / len(rs))))
        xs, mp, ipc = zip(*pts)
        kw = dict(color=c, marker=m, markersize=SIZE_MARKERS[i],
                  markeredgecolor=SURFACE, markeredgewidth=1, zorder=2 + i, label=label)
        (ln,) = a1.plot(xs, mp, **kw)
        a2.plot(xs, ipc, **kw)
        handles[label] = ln
        print(f"    {key:<11}" + "  ".join(f"{x / 8:.1f}: {a:.2f} / {b:.3f}"
                                         for x, a, b in pts))
    for ax in (a1, a2):
        ax.set_xscale("log", base=2)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.set_xlabel("predictor storage (Kbit)", fontsize=8, color=INK2)
    a1.set_ylim(0, max(max(l.get_ydata()) for l in a1.lines) * 1.12)
    a1.set_title("Mean conditional MPKI (lower is better)", fontsize=9, loc="left")
    lo = min(min(l.get_ydata()) for l in a2.lines)
    hi = max(max(l.get_ydata()) for l in a2.lines)
    a2.set_ylim(lo - 0.05 * (hi - lo) - 0.02, hi + 0.12 * (hi - lo))
    a2.set_title("IPC, geomean (higher is better)", fontsize=9, loc="left")
    finish(fig, "size_summary",
           f"Predictors vs. storage ({len(wls)} workloads)",
           (list(handles.values()), list(handles)),
           subtitle="Each predictor's sizes span a different storage range; compare at equal x.")


if __name__ == "__main__":
    rows = load("size")
    if rows is None:
        raise SystemExit("no results/processed/size.csv: run analysis/parse_stats.py size")
    print(f"size: {len(rows)} runs")
    plot_size(rows)
