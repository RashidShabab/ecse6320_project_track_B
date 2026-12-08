"""Shared style, data loading and figure helpers for the analysis/plot_*.py scripts.

Reads results/processed/<experiment>.csv (made by parse_stats.py) and writes
figures/<name>.png. Colour follows the predictor in every figure.
"""
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, to_rgb  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results" / "processed"
OUT = ROOT / "figures"

# Colour follows the predictor everywhere (never its rank in a given figure).
# Categorical slots 1-8 of the default validated palette; marker = second cue.
STYLE = {
    "gshare":      ("#257de0", "o", "gshare"),
    "fgshare":     ("#f47230", "s", "filtered gshare"),
    "fgshare-nh":  ("#00b894", "^", "filtered gshare, biased out of history"),
    "bimodal":     ("#f2a600", "D", "bimodal"),
    "tournament":  ("#ee7fac", "v", "tournament"),
    "bimode":      ("#008a17", "h", "bi-mode"),
    "tagescl64":   ("#6a4ce2", "X", "TAGE-SC-L 64KB"),
}
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
SURFACE = "#ffffff"
# Series drawn in this order get decreasing marker sizes, so coinciding points stay
# visible as concentric marks (each with a surface-colour ring).
MARKER_SIZE = [7.5, 5.5, 3.8, 3.8]
# Four-predictor figures (size): bimodal rarely overlaps the others, so keep all >= 6.
SIZE_MARKERS = [8, 7.5, 6.5, 6]
# Diverging pair (blue = better, red = worse) with a neutral grey midpoint.
DIV_NEG, DIV_MID, DIV_POS = "#257de0", "#efefef", "#ec4647"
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


def finish(fig, name, title, handles=None, subtitle=None):
    """Title (and optional subtitle) top-left; legend on its own row below them."""
    h = fig.get_figheight()
    line = 0.22 / h                      # one text row, in figure fraction
    fig.suptitle(title, x=0.01, y=0.995, ha="left", va="top", fontsize=11,
                 fontweight="bold")
    top = 1 - 1.4 * line
    if subtitle:
        fig.text(0.01, top, subtitle, ha="left", va="top", fontsize=8.5, color=INK2)
        top -= line
    if handles:
        fig.legend(*handles, loc="upper left", ncol=len(handles[0]), fontsize=8,
                   bbox_to_anchor=(0.005, top + 0.2 * line))
        top -= 1.1 * line
    fig.tight_layout(rect=(0, 0, 1, top))
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png")
    plt.close(fig)
    print(f"  -> {OUT / name}.png")


def lines_by_workload(rows, xfun, yfield, keys, workloads, name, title, xlabel, ylabel,
                      logx=True, xticks=None, xticklabels=None, msizes=MARKER_SIZE):
    fig, axes = grid(len(workloads))
    handles = {}
    for ax, wl in zip(axes, workloads):
        ymax = 0
        for i, key in enumerate(keys):
            pts = sorted((xfun(r), r[yfield]) for r in rows
                         if r["workload"] == wl and series_key(r) == key
                         and xfun(r) is not None)
            if not pts:
                continue
            c, m, label = STYLE.get(key, ("#7f7f7f", "o", key))
            (ln,) = ax.plot(*zip(*pts), color=c, marker=m, label=label,
                            markersize=msizes[min(i, len(msizes) - 1)],
                            markeredgecolor=SURFACE, markeredgewidth=1, zorder=2 + i)
            handles[label] = ln
            ymax = max(ymax, max(y for _, y in pts))
        ax.set_title(wl, fontsize=9, loc="left")
        if logx:
            ax.set_xscale("log", base=2)
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        if xticks:
            ax.set_xticks(xticks, xticklabels or [f"{v:g}" for v in xticks])
            ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        # headroom so top markers are not clipped
        ax.set_ylim(0, ymax * 1.12 if ymax > 0 else 1)
        ax.set_xlabel(xlabel, fontsize=8, color=INK2)
        ax.set_ylabel(ylabel, fontsize=8, color=INK2)
    finish(fig, name, title, (list(handles.values()), list(handles)) if len(handles) > 1 else None)


def kbits(r):
    return r["storage_bits"] / 1024 if isinstance(r["storage_bits"], float) else None


ALL_WL = ["sorted", "random", "biased", "correlated", "pattern4", "pattern8", "pattern16",
          "pattern32", "pattern64", "interp", "sort", "bfs", "ptrchase"]


def gshare_budget(r):
    """Budget in gshare counters: gshare eN, fgshare e(N/2) + filter (same bits)."""
    return knob(r, "e") * (2 if r["bp"] == "fgshare" else 1)
