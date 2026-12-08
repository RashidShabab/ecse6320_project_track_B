#!/usr/bin/env python3
"""filter: filtered gshare vs. gshare at equal storage (main experiment).

Usage: python3 analysis/plot_filter.py   (reads results/processed/filter.csv)
"""
from plotstyle import *  # noqa: F401,F403  (plt, math, style constants and helpers)


def plot_filter(rows):
    keys = ["gshare", "fgshare", "fgshare-nh"]
    main = [r for r in rows if not any(knob(r, p) is not None for p in ("f", "c", "h"))]
    ticks = sorted({round(kbits(r), 1) for r in main})
    lines_by_workload(main, kbits, "cond_mpki", keys, KEY_WL, "filter_mpki",
                      "Conditional MPKI vs. predictor storage (equal budgets)",
                      "storage (Kbit)", "MPKI", xticks=ticks)
    lines_by_workload(main, kbits, "ipc", keys, KEY_WL, "filter_ipc",
                      "IPC vs. predictor storage (equal budgets)", "storage (Kbit)", "IPC",
                      xticks=ticks)
    plot_filter_summary(main, keys)
    plot_filter_delta(main)
    plot_filter_sensitivity(rows)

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




def plot_filter_summary(main, keys):
    """Headline: mean MPKI over all workloads, and geomean IPC relative to gshare."""
    wls = [w for w in ALL_WL if any(r["workload"] == w for r in main)]
    v = {(series_key(r), gshare_budget(r), r["workload"]): r for r in main}
    budgets = sorted({gshare_budget(r) for r in main})
    bits = {b: v[("gshare", b, wls[0])]["storage_bits"] / 1024 for b in budgets}
    xs = [bits[b] for b in budgets]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4))
    handles = {}
    print("\n  summary (mean cond MPKI over %d workloads; geomean IPC vs gshare)" % len(wls))
    for i, key in enumerate(keys):
        c, m, label = STYLE[key]
        mean = [sum(v[(key, b, w)]["cond_mpki"] for w in wls) / len(wls) for b in budgets]
        rel = [math.prod(v[(key, b, w)]["ipc"] / v[("gshare", b, w)]["ipc"]
                         for w in wls) ** (1 / len(wls)) for b in budgets]
        kw = dict(color=c, marker=m, markersize=MARKER_SIZE[i], markeredgecolor=SURFACE,
                  markeredgewidth=1, zorder=2 + i, label=label)
        (ln,) = a1.plot(xs, mean, **kw)
        a2.plot(xs, rel, **kw)
        handles[label] = ln
        print(f"    {key:<11}" + "  ".join(f"{b}: {mm:.2f} / {rr:.3f}"
                                         for b, mm, rr in zip(budgets, mean, rel)))
    for ax in (a1, a2):
        ax.set_xscale("log", base=2)
        ax.set_xticks(xs, [f"{x:.1f}".rstrip("0").rstrip(".") for x in xs])
        ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.set_xlabel("predictor storage (Kbit)", fontsize=8, color=INK2)
    a1.set_ylim(0, max(max(l.get_ydata()) for l in a1.lines) * 1.12)
    a1.set_title("Mean conditional MPKI (lower is better)", fontsize=9, loc="left")
    a2.axhline(1.0, color=INK2, linewidth=0.8, zorder=1)
    lo = min(min(l.get_ydata()) for l in a2.lines)
    a2.set_ylim(min(0.9, lo - 0.01), 1.02)
    a2.set_title("IPC relative to gshare, geomean (higher is better)", fontsize=9, loc="left")
    finish(fig, "filter_summary",
           f"Filtered gshare vs. gshare at equal storage ({len(wls)} workloads)",
           (list(handles.values()), list(handles)))


def plot_filter_delta(main):
    """Per-workload MPKI change vs. gshare at equal storage (diverging heatmap)."""
    wls = [w for w in ALL_WL if any(r["workload"] == w for r in main)]
    v = {(series_key(r), gshare_budget(r), r["workload"]): r["cond_mpki"] for r in main}
    budgets = sorted({gshare_budget(r) for r in main})
    cmap = LinearSegmentedColormap.from_list("div", [DIV_NEG, DIV_MID, DIV_POS])
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 5.2), sharey=True)
    for ax, key in zip(axes, ("fgshare", "fgshare-nh")):
        grid_v, text = [], []
        for w in wls:
            row, trow = [], []
            for b in budgets:
                g, f = v[("gshare", b, w)], v[(key, b, w)]
                if max(g, f) < 0.5:          # both near zero: a % change is noise
                    row.append(0.0)
                    trow.append("~0")
                else:
                    pct = 100 * (f / g - 1) if g > 0 else 100.0
                    row.append(max(-100.0, min(100.0, pct)))
                    trow.append("0%" if abs(pct) < 0.5 else f"{pct:+.0f}%")
            grid_v.append(row)
            text.append(trow)
        ax.imshow(grid_v, cmap=cmap, vmin=-100, vmax=100, aspect="auto")
        for i, trow in enumerate(text):
            for j, s in enumerate(trow):
                r, g_, b_ = cmap((grid_v[i][j] + 100) / 200)[:3]
                lum = 0.2126 * r + 0.7152 * g_ + 0.0722 * b_
                ax.text(j, i, s, ha="center", va="center", fontsize=7.5,
                        color="white" if lum < 0.5 else INK)
        ax.set_xticks(range(len(budgets)), [f"{b:,}" for b in budgets])
        ax.set_xlabel("budget (gshare counters)", fontsize=8, color=INK2)
        ax.set_title(STYLE[key][2], fontsize=9, loc="left")
        ax.grid(False)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(length=0)
    axes[0].set_yticks(range(len(wls)), wls)
    finish(fig, "filter_delta", "Conditional MPKI change vs. gshare at equal storage",
           subtitle="blue = fewer mispredictions, red = more; colour clipped at ±100 %; "
                    "~0 = both under 0.5 MPKI")


def plot_filter_sensitivity(rows):
    """Confidence bits and filter size at the 1,024-counter budget: MPKI vs. storage."""
    wls = [w for w in ALL_WL if any(r["workload"] == w for r in rows)]

    def mean(sel):
        rs = [r for r in rows if sel(r)]
        return sum(r["cond_mpki"] for r in rs) / len(rs), rs[0]["storage_bits"]
    base = lambda r: r["bp"] == "fgshare" and knob(r, "e") == 512 and "nh" not in str(r["knobs"])
    g_m, g_bits = mean(lambda r: r["bp"] == "gshare" and knob(r, "e") == 1024)
    conf = [(c, *mean(lambda r, c=c: base(r) and (knob(r, "c") == c if c != 3 else
                                                   knob(r, "c") is None and knob(r, "f") is None)))
            for c in (1, 2, 3, 4, 5)]
    filt = [(f, *mean(lambda r, f=f: base(r) and knob(r, "f") == f)) for f in (32, 64, 128)]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.axhline(g_m, color=STYLE["gshare"][0], linewidth=1.2, zorder=1)
    ax.axvline(g_bits, color=INK2, linewidth=0.8, linestyle=(0, (3, 3)), zorder=1)
    ax.annotate(f"gshare, 1,024 counters ({g_m:.2f} MPKI, {g_bits:,.0f} bits)", (0.02, g_m),
                xycoords=("axes fraction", "data"), xytext=(0, -11),
                textcoords="offset points", fontsize=7.5, color=INK)
    c_, m_, _ = STYLE["fgshare"]
    kw = dict(color=c_, markeredgecolor=SURFACE, markeredgewidth=1, zorder=3)
    ax.plot([b for _, _, b in conf], [m for _, m, _ in conf], marker=m_, markersize=7,
            label="filtered gshare, conf bits 1-5 (256-entry filter)", **kw)
    for c, m, b in conf:
        ax.annotate(f"{c}b", (b, m), xytext=(0, 7), textcoords="offset points",
                    ha="center", fontsize=7.5, color=INK)
    ax.plot([b for _, _, b in filt], [m for _, m, _ in filt], marker="o", markersize=5.5,
            linestyle="none", color=STYLE["fgshare-nh"][0], markeredgecolor=SURFACE,
            markeredgewidth=1, zorder=4, label="filtered gshare, filter 32/64/128 entries (3b)")
    ax.set_xlabel("predictor storage (bits); dashed = gshare budget", fontsize=8, color=INK2)
    ax.set_ylabel("mean conditional MPKI", fontsize=8, color=INK2)
    lo = min([g_m] + [m for _, m, _ in conf + filt]); hi = max([g_m] + [m for _, m, _ in conf])
    ax.set_ylim(lo - 0.8, hi + 0.8)
    ax.legend(fontsize=7.5, loc="upper right")
    print("\n  sensitivity at 1,024-counter budget (mean MPKI, bits): gshare "
          f"{g_m:.2f} {g_bits:.0f}; " + "; ".join(f"c{c} {m:.2f} {b:.0f}" for c, m, b in conf)
          + "; " + "; ".join(f"f{f} {m:.2f} {b:.0f}" for f, m, b in filt))
    finish(fig, "filter_sensitivity",
           f"Filter settings at the 1,024-counter budget ({len(wls)} workloads)")


if __name__ == "__main__":
    rows = load("filter")
    if rows is None:
        raise SystemExit("no results/processed/filter.csv: run analysis/parse_stats.py filter")
    print(f"filter: {len(rows)} runs")
    plot_filter(rows)
