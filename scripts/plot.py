#!/usr/bin/env python3
"""Figures for the report, from results/<experiment>.csv (made by parse_stats.py).

Usage: scripts/plot.py [experiment ...]      (default: every CSV that exists)
Writes results/plots/<name>.png and prints the numbers behind key claims.
Experiments whose CSV is missing are skipped.
"""
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
OUT = RES / "plots"

# Colour follows the predictor everywhere (never its rank in a given figure).
# Categorical slots 1-8 of the default validated palette; marker = second cue.
STYLE = {
    "gshare":      ("#257de0", "o", "gshare"),
    "fgshare":     ("#f47230", "s", "filtered gshare"),
    "fgshare-nh":  ("#00b894", "^", "filtered gshare, biased out of history"),
    "bimodal":     ("#f2a600", "D", "bimodal"),
    "tournament":  ("#ee7fac", "v", "tournament"),
    "bimode":      ("#6a4ce2", "P", "bi-mode"),
    "tagescl64":   ("#008a17", "X", "TAGE-SC-L 64KB"),
}
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "lines.linewidth": 2, "lines.markersize": 5, "savefig.dpi": 200,
    "legend.frameon": False,
})

KEY_WL = ["biased", "correlated", "pattern8", "pattern16", "interp", "sort", "bfs", "random"]


def load(exp):
    f = RES / f"{exp}.csv"
    if not f.exists():
        return None
    rows = list(csv.DictReader(f.open()))
    for r in rows:
        for k, v in r.items():
            try:
                r[k] = float(v)
            except (TypeError, ValueError):
                pass
        if r["checksum"] != "ok":
            print(f"  warning: {r['run']} checksum {r['checksum']}")
    return rows


def knob(r, prefix):
    for part in str(r["knobs"]).split("-"):
        if part.startswith(prefix) and part[len(prefix):].isdigit():
            return int(part[len(prefix):])
    return None


def series_key(r):
    return "fgshare-nh" if r["bp"] == "fgshare" and "nh" in str(r["knobs"]).split("-") else r["bp"]


def grid(n, ncols=4, w=2.6, h=2.1):
    nrows = math.ceil(n / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(w * ncols, h * nrows + 0.6), squeeze=False)
    for ax in axes.flat[n:]:
        ax.set_visible(False)
    return fig, axes.flat


def finish(fig, name, title, handles=None):
    fig.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold")
    if handles:
        fig.legend(*handles, loc="upper right", ncol=len(handles[0]), fontsize=8,
                   bbox_to_anchor=(0.99, 0.995))
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png")
    plt.close(fig)
    print(f"  -> {OUT / name}.png")


def lines_by_workload(rows, xfun, yfield, keys, workloads, name, title, xlabel, ylabel,
                      logx=True):
    fig, axes = grid(len(workloads))
    handles = {}
    for ax, wl in zip(axes, workloads):
        for key in keys:
            pts = sorted((xfun(r), r[yfield]) for r in rows
                         if r["workload"] == wl and series_key(r) == key
                         and xfun(r) is not None)
            if not pts:
                continue
            c, m, label = STYLE.get(key, ("#7f7f7f", "o", key))
            (ln,) = ax.plot(*zip(*pts), color=c, marker=m, label=label)
            handles[label] = ln
        ax.set_title(wl, fontsize=9, loc="left")
        if logx:
            ax.set_xscale("log", base=2)
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.set_ylim(bottom=0)
        ax.set_xlabel(xlabel, fontsize=8, color=INK2)
        ax.set_ylabel(ylabel, fontsize=8, color=INK2)
    finish(fig, name, title, (list(handles.values()), list(handles)) if len(handles) > 1 else None)


def kbits(r):
    return r["storage_bits"] / 1024 if isinstance(r["storage_bits"], float) else None


# ---------------------------------------------------------------- figures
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


def plot_filter(rows):
    keys = ["gshare", "fgshare", "fgshare-nh"]
    main = [r for r in rows if not any(knob(r, p) is not None for p in ("f", "c", "h"))]
    lines_by_workload(main, kbits, "cond_mpki", keys, KEY_WL, "filter_mpki",
                      "Conditional MPKI vs. predictor storage (equal budgets)",
                      "storage (Kbit)", "MPKI")
    lines_by_workload(main, kbits, "ipc", keys, KEY_WL, "filter_ipc",
                      "IPC vs. predictor storage (equal budgets)", "storage (Kbit)", "IPC")

    # Table: relative MPKI change of fgshare vs gshare at each budget
    # (budget in 2-bit counters: gshare eN, fgshare e(N/2) + filter).
    def budget(r):
        return knob(r, "e") * (2 if r["bp"] == "fgshare" else 1)
    g = {(r["workload"], budget(r)): r for r in main if r["bp"] == "gshare"}
    print("\n  fgshare vs gshare: conditional MPKI change at equal storage "
          "(budget in counters; negative = better)")
    for key in ("fgshare", "fgshare-nh"):
        print(f"  {key}")
        for wl in KEY_WL + ["sorted", "pattern4", "pattern32", "pattern64", "ptrchase"]:
            cells = []
            for r in sorted((r for r in main if series_key(r) == key and r["workload"] == wl),
                            key=budget):
                base = g.get((wl, budget(r)))
                if not base:
                    continue
                if base["cond_mpki"] > 0.05:
                    d = f"{100 * (r['cond_mpki'] / base['cond_mpki'] - 1):+6.1f}%"
                else:
                    d = f"{r['cond_mpki'] - base['cond_mpki']:+.2f}MPKI"
                cells.append(f"{budget(r):>5}: {d}")
            if cells:
                print(f"    {wl:<11}" + "  ".join(cells))

    # Regression check: fgshare with no filter must equal gshare-e2048 (compare run).
    cmp_rows = load("compare") or []
    ref = {r["workload"]: r for r in cmp_rows if r["bp"] == "gshare"}
    f0 = [r for r in rows if r["bp"] == "fgshare" and knob(r, "f") == 0]
    if f0:
        bad = [r["workload"] for r in f0 if r["workload"] in ref
               and r["cond_mispred"] != ref[r["workload"]]["cond_mispred"]]
        print(f"\n  regression check (fgshare filter=0 vs gshare e2048): "
              f"{'all ' + str(len(f0)) + ' identical' if not bad else 'DIFFER on ' + ', '.join(bad)}")

    # Filter sensitivity at the 1K-counter budget.
    sens = [r for r in rows if r["bp"] == "fgshare" and knob(r, "e") == 512
            and "nh" not in str(r["knobs"])]
    if sens:
        def label(r):
            return (f"conf={knob(r, 'c')}b" if knob(r, "c") is not None
                    else f"filter={knob(r, 'f')}" if knob(r, "f") is not None
                    else "default (filter=256, conf=3b)")
        print("\n  filter sensitivity at 512-counter gshare (cond MPKI; filtered fraction)")
        for wl in KEY_WL:
            cells = [f"{label(r)}: {r['cond_mpki']:.1f} ({100 * r['filtered_frac']:.0f}%)"
                     for r in sorted((r for r in sens if r["workload"] == wl), key=label)]
            print(f"    {wl:<11}" + " | ".join(cells))


def plot_hist(rows):
    wls = [w for w in ["correlated", "bfs", "sort", "interp", "biased", "pattern8", "pattern16"]
           if any(r["workload"] == w for r in rows)]
    lines_by_workload(rows, lambda r: knob(r, "h"), "cond_mpki", ["gshare"], wls, "hist_mpki",
                      "gshare (2,048 counters): conditional MPKI vs. history length",
                      "history bits", "MPKI", logx=False)


def plot_size(rows):
    keys = ["bimodal", "gshare", "tournament", "bimode"]
    lines_by_workload(rows, kbits, "cond_mpki", keys, KEY_WL, "size_mpki",
                      "Conditional MPKI vs. predictor storage", "storage (Kbit)", "MPKI")


def plot_penalty(rows):
    wls = [w for w in ["random", "correlated", "sort", "bfs", "interp", "biased", "pattern16",
                       "ptrchase"] if any(r["workload"] == w for r in rows)]
    for k, label, name in (("d", "extra front-end cycles", "penalty_depth"),
                           ("rob", "ROB entries", "penalty_rob")):
        sub = [r for r in rows if knob(r, k) is not None]
        if sub:
            lines_by_workload(sub, lambda r, k=k: knob(r, k),
                              "ipc", ["bimodal", "tagescl64"], wls, name,
                              f"IPC vs. {label}", label, "IPC", logx=(k == "rob"))


PLOTS = {"compare": plot_compare, "filter": plot_filter, "hist": plot_hist,
         "size": plot_size, "penalty": plot_penalty}


def main():
    exps = sys.argv[1:] or list(PLOTS)
    for exp in exps:
        rows = load(exp)
        if rows is None:
            print(f"{exp}: no results/{exp}.csv, skipped")
            continue
        print(f"{exp}: {len(rows)} runs")
        PLOTS[exp](rows)


if __name__ == "__main__":
    main()
