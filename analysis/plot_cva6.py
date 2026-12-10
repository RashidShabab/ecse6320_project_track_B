#!/usr/bin/env python3
"""cva6: the filtered gshare inside the CVA6 core (Verilator RTL), at equal storage.

Usage: python3 analysis/plot_cva6.py   (reads results/processed/cva6.csv, and filter.csv
for the gem5 comparison)

Figures
  cva6_summary.png  mean conditional MPKI and geomean IPC vs storage, with CVA6's own BHT
  cva6_delta.png    per-workload MPKI change vs gshare at equal storage
  cva6_vs_gem5.png  the same predictor and budget on CVA6 (in-order RTL) vs gem5 (O3 model)
"""
from plotstyle import *  # noqa: F401,F403

KEYS = ["gshare", "fgshare", "fgshare-nh"]
BHT = ("#1f1f1f", "P", "CVA6 BHT (128 x 2-bit)")


def geomean(xs):
    xs = list(xs)
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float("nan")


def by(rows):
    return {(r["bp"], int(r["budget"]), r["workload"]): r for r in rows}


def plot_summary(rows):
    v = by(rows)
    wls = sorted({r["workload"] for r in rows})
    budgets = sorted({int(r["budget"]) for r in rows if r["bp"] != "cva6bht"})
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.0, 3.6))
    print("\n  mean conditional MPKI / geomean IPC relative to gshare (all 12 workloads)")
    for i, key in enumerate(KEYS):
        c, m, lab = STYLE[key]
        xs, mp, ip = [], [], []
        for b in budgets:
            sel = [v.get((key, b, w)) for w in wls]
            gs = [v.get(("gshare", b, w)) for w in wls]
            if None in sel or None in gs:
                continue
            xs.append(sel[0]["storage_bits"] / 1024)
            mp.append(sum(r["cond_mpki"] for r in sel) / len(sel))
            ip.append(geomean(r["ipc"] / g["ipc"] for r, g in zip(sel, gs)))
        kw = dict(color=c, marker=m, markersize=MARKER_SIZE[i], markeredgecolor=SURFACE,
                  markeredgewidth=1, label=lab, zorder=3 + i)
        a1.plot(xs, mp, **kw)
        a2.plot(xs, ip, **kw)
        print(f"    {key:<11}" + "  ".join(f"{b:>5}: {p:5.2f} / {q:.3f}"
                                           for b, p, q in zip(budgets, mp, ip)))
    bht = [v.get(("cva6bht", 0, w)) for w in wls]
    if None not in bht:
        bm = sum(r["cond_mpki"] for r in bht) / len(bht)
        g1 = [v[("gshare", budgets[0], w)] for w in wls]
        bi = geomean(r["ipc"] / g["ipc"] for r, g in zip(bht, g1))
        x = bht[0]["storage_bits"] / 1024
        a1.plot([x], [bm], linestyle="none", color=BHT[0], marker=BHT[1], markersize=8,
                markeredgecolor=SURFACE, label=BHT[2], zorder=6)
        a2.plot([x], [bi], linestyle="none", color=BHT[0], marker=BHT[1], markersize=8,
                markeredgecolor=SURFACE, zorder=6)
        print(f"    cva6bht    {bm:.2f} MPKI; IPC {bi:.3f} x gshare-{budgets[0]}")
    for ax in (a1, a2):
        ax.set_xscale("log", base=2)
        ax.set_xlabel("predictor storage (Kbit)", fontsize=8, color=INK2)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
    a1.set_ylabel("mean conditional MPKI", fontsize=8, color=INK2)
    a2.set_ylabel("IPC / gshare at the same budget (geomean)", fontsize=8, color=INK2)
    a2.axhline(1.0, color=INK2, linewidth=0.8, zorder=1)
    a1.set_ylim(bottom=0)
    finish(fig, "cva6_summary", "CVA6 (RTL): filtered gshare vs gshare at equal storage",
           handles=a1.get_legend_handles_labels(),
           subtitle="12 workloads; CVA6 BHT point = the core's stock predictor, "
                    "IPC relative to gshare-256")


def plot_delta(rows):
    v = by(rows)
    wls = [w for w in ALL_WL if any(r["workload"] == w for r in rows)]
    budgets = sorted({int(r["budget"]) for r in rows if r["bp"] != "cva6bht"})
    cmap = LinearSegmentedColormap.from_list("div", [DIV_NEG, DIV_MID, DIV_POS])
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 5.2), sharey=True)
    for ax, key in zip(axes, ("fgshare", "fgshare-nh")):
        grid_v, text = [], []
        for w in wls:
            row, trow = [], []
            for b in budgets:
                g, f = v.get(("gshare", b, w)), v.get((key, b, w))
                if g is None or f is None:
                    row.append(0.0)
                    trow.append("")
                    continue
                g, f = g["cond_mpki"], f["cond_mpki"]
                if max(g, f) < 0.5:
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
    finish(fig, "cva6_delta", "CVA6: conditional MPKI change vs gshare at equal storage",
           subtitle="blue = fewer mispredictions, red = more; clipped at ±100 %; "
                    "~0 = both under 0.5 MPKI")


def plot_vs_gem5(rows):
    g5 = load("filter")
    if not g5:
        return
    g5 = {(series_key(r), gshare_budget(r), r["workload"]): r for r in g5
          if not any(knob(r, p) is not None for p in ("f", "c", "h"))}
    fig, ax = plt.subplots(figsize=(4.8, 4.6))
    pairs = []
    for i, key in enumerate(KEYS):
        c, m, lab = STYLE[key]
        pts = [(g5[(key, int(r["budget"]), r["workload"])]["cond_mpki"], r["cond_mpki"],
                r["workload"]) for r in rows if r["bp"] == key
               and (key, int(r["budget"]), r["workload"]) in g5]
        pairs += pts
        ax.plot([max(p[0], 0.01) for p in pts], [max(p[1], 0.01) for p in pts],
                linestyle="none", marker=m, color=c, markersize=MARKER_SIZE[i],
                markeredgecolor=SURFACE, markeredgewidth=0.8, label=lab, alpha=0.9)
    ax.plot([0.01, 300], [0.01, 300], color=INK2, linewidth=0.8, zorder=1)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("gem5 O3: conditional MPKI", fontsize=8, color=INK2)
    ax.set_ylabel("CVA6 RTL: conditional MPKI", fontsize=8, color=INK2)
    if pairs:
        lx = [math.log10(max(a, 0.01)) for a, _, _ in pairs]
        ly = [math.log10(max(b, 0.01)) for _, b, _ in pairs]
        n = len(lx)
        mx, my = sum(lx) / n, sum(ly) / n
        sxy = sum((a - mx) * (b - my) for a, b in zip(lx, ly))
        r = sxy / math.sqrt(sum((a - mx) ** 2 for a in lx) * sum((b - my) ** 2 for b in ly))
        print(f"\n  CVA6 vs gem5, same predictor/budget/workload: {n} pairs, "
              f"Pearson r (log MPKI) = {r:.3f}")
        far = sorted(pairs, key=lambda p: -abs(math.log((p[1] + 0.1) / (p[0] + 0.1))))[:8]
        print("  largest differences (gem5 -> CVA6 MPKI):")
        for a, b, w in far:
            print(f"    {w:<11} {a:7.2f} -> {b:7.2f}")
    finish(fig, "cva6_vs_gem5", "Same predictor, two models",
           handles=ax.get_legend_handles_labels(),
           subtitle="each point: one predictor, budget and workload; line = equal MPKI")


def print_penalty(rows):
    """Cycles per extra misprediction: regress cycles on mispredictions across the
    predictor configurations of one workload (same instructions, different predictors)."""
    print("\n  CVA6 cycles per conditional misprediction (slope across all configurations)")
    for wl in [w for w in ALL_WL if any(r["workload"] == w for r in rows)]:
        pts = [(r["cond_mispred"], r["cycles"]) for r in rows if r["workload"] == wl]
        if len(pts) < 3:
            continue
        n = len(pts)
        mx = sum(p[0] for p in pts) / n
        my = sum(p[1] for p in pts) / n
        sxx = sum((p[0] - mx) ** 2 for p in pts)
        if sxx < 1e3:
            continue
        slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx
        syy = sum((p[1] - my) ** 2 for p in pts)
        r = slope * math.sqrt(sxx / syy) if syy else float("nan")
        print(f"    {wl:<11} {slope:5.2f} cycles/mispredict (r = {r:.3f}, "
              f"mispredicts {min(p[0] for p in pts):.0f}-{max(p[0] for p in pts):.0f})")


def print_table(rows):
    v = by(rows)
    budgets = sorted({int(r["budget"]) for r in rows if r["bp"] != "cva6bht"})
    print("\n  conditional MPKI per workload (CVA6)")
    head = "    " + f"{'workload':<11}{'bht':>7}" + "".join(
        f"{k[:2] + ('nh' if 'nh' in k else '') + str(b):>9}" for b in budgets for k in KEYS)
    print(head)
    for w in [w for w in ALL_WL if any(r["workload"] == w for r in rows)]:
        cells = [v.get(("cva6bht", 0, w))] + [v.get((k, b, w)) for b in budgets for k in KEYS]
        fmt = [f"{c['cond_mpki']:.2f}" if c else "-" for c in cells]
        print(f"    {w:<11}{fmt[0]:>7}" + "".join(f"{s:>9}" for s in fmt[1:]))
    ff = [r for r in rows if r["bp"].startswith("fgshare")]
    if ff:
        print("\n  filtered fraction of conditional branches (fgshare, 1,024 budget)")
        for w in ALL_WL:
            r = v.get(("fgshare", 1024, w))
            if r:
                print(f"    {w:<11} {100 * r['filtered_frac']:5.1f} %  "
                      f"filter mispredicts {r['filter_mispred']:.0f}")
    print(f"\n  desync events (all runs): {sum(r['desync'] for r in rows):.0f}; "
          f"checksums ok: {sum(r['checksum'] == 'ok' for r in rows)}/{len(rows)}")


def main():
    rows = load("cva6")
    if not rows:
        print("cva6: no CSV")
        return
    print_table(rows)
    plot_summary(rows)
    plot_delta(rows)
    plot_vs_gem5(rows)
    print_penalty(rows)


if __name__ == "__main__":
    main()
