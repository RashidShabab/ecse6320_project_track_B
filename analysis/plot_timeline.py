#!/usr/bin/env python3
"""Chronological diagram of every experiment run in the project.

Writes, from one event list:
  figures/experiment_timeline.drawio   editable in draw.io (black and white)
  figures/experiment_timeline.png      the same layout, for the report

Box border: solid = completed, dashed = superseded or stopped, dotted = pending.
Arrows: one result led to the next run. Dates come from the run directories, sweep
logs, git history and docs/NOTES.md.
"""
import html
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "figures"

LANES = {"gem5": "gem5 simulation (O3, SE mode)", "rtl": "Standalone RTL (Icarus / Yosys)",
         "cva6": "CVA6 core (Verilator RTL)"}
LANE_X = {"gem5": 40, "rtl": 400, "cva6": 760}
BW, BH, ROW, BAND = 320, 66, 84, 44
TOP = 70

# (band title, [ (row, lane, id, title, detail, outcome, status) ])
BANDS = [
    ("19 Nov 2026: gem5 baseline and validation", [
        (0, "gem5", "setup", "Setup and workload checks",
         "gem5 v26, 13 RISC-V variants vs QEMU",
         "argv bug worked around; m5op macro fixed", "done"),
        (1, "gem5", "smoke", "smoke: 13 runs",
         "tournament, default sizes", "matches the predicted outcomes", "done"),
        (2, "gem5", "cmp1", "compare v1: 8 predictors x 13",
         "first comparison", "two flawed workloads found", "superseded"),
        (3, "gem5", "cmp", "compare: 117 runs",
         "9 predictors x 13, fixed workloads", "bimodal/global on correlated = 1.50", "done"),
    ]),
    ("6-7 Dec 2026: the proposal", [
        (4, "gem5", "unit", "FilteredGshareBP unit tests",
         "ASan/UBSan, wrong-path injection", "filter=0 equals gshare", "done"),
        (5, "gem5", "filter", "filter: 260 runs",
         "gshare vs fgshare vs nh, 4 budgets", "filter loses at every budget", "done"),
        (5, "rtl", "rtlsim", "RTL vs gem5 vectors + Yosys",
         "12 configs x 4 traces", "48/48 match; area within ~1 %", "done"),
        (6, "gem5", "hist", "hist: 63 runs",
         "gshare history 1-24 bits", "correlated best at 2 bits", "done"),
        (7, "gem5", "size", "size: 260 runs",
         "4 predictors x 256-64K entries", "tournament best; bimodal flat", "done"),
        (8, "gem5", "pen1", "penalty v1",
         "+8/+16 front-end cycles", "52 runs panic (O3 time buffers)", "superseded"),
        (9, "gem5", "pen", "penalty: 208 runs",
         "depth +0..16, ROB 64-512", "1.00 cycle per mispredict per stage", "done"),
        (10, "rtl", "rtlwp", "RTL wrong-path + mutation tests",
         "up to 5 wrong-path predictions", "44/44 pass; 10/10 bugs caught", "done"),
    ]),
    ("9-10 Dec 2026: filtered gshare inside CVA6", [
        (11, "rtl", "core", "fgshare_core vs gem5 vectors",
         "2 ports, runtime sizing", "88/88 match", "done"),
        (11, "cva6", "int", "CVA6 integration + first run",
         "branch queue, perf events", "pattern4: checksum ok, 0 desync", "done"),
        (12, "rtl", "syn2", "Yosys: second predict port",
         "1K budget, 1 vs 2 ports", "logic depth 19 -> 37", "done"),
        (12, "cva6", "sw1", "sweep v1: 169 runs planned",
         "13 configs x 13 workloads", "stopped; matrix reduced", "superseded"),
        (13, "rtl", "eqv", "Port fix + equivalence test",
         "2 x 200K random cycles", "identical; depth 37 -> 22", "done"),
        (14, "cva6", "sw2", "sweep v2: 120 runs",
         "10 configs x 12 workloads", "28 valid; stopped (low memory)", "superseded"),
        (15, "cva6", "sw3", "sweep v2, remaining 92 runs",
         "sorted: counting-sort setup", "120/120 valid, 0 desync; filter loses", "done"),
    ]),
]
ARROWS = [("cmp1", "cmp", "workloads fixed"), ("pen1", "pen", "buffers sized"),
          ("syn2", "eqv", "slot 1 assumes not taken"), ("sw1", "sw2", "drop 16K, ptrchase"),
          ("sw2", "sw3", "resume"), ("core", "int", ""), ("filter", "rtlsim", "")]


def layout():
    boxes, bands, y = {}, [], TOP
    last_row = -1
    for title, events in BANDS:
        y0 = y
        y += BAND
        rows = sorted({e[0] for e in events})
        row_y = {}
        for r in rows:
            row_y[r] = y
            y += ROW
        for r, lane, eid, t, d, o, st in events:
            boxes[eid] = (LANE_X[lane], row_y[r], t, d, o, st)
        bands.append((title, y0, y))
        y += 12
        last_row = rows[-1]
    return boxes, bands, y


def drawio(boxes, bands, height):
    cells, n = [], [1]
    B = "strokeColor=#000000;fontColor=#000000;"

    def nid():
        n[0] += 1
        return f"c{n[0]}"

    def esc(s):
        return html.escape(s, quote=True)

    W = LANE_X["cva6"] + BW + 40
    cells.append(f'<mxCell id="title" value="{esc("<b>Experiments in chronological order</b>")}" '
                 f'style="text;html=1;{B}align=left;fontSize=16;fillColor=none;strokeColor=none;" '
                 f'vertex="1" parent="1"><mxGeometry x="40" y="8" width="600" height="26" as="geometry"/></mxCell>')
    for lane, name in LANES.items():
        cells.append(f'<mxCell id="{nid()}" value="{esc("<b>" + name + "</b>")}" style="text;html=1;{B}'
                     f'align=center;fontSize=12;fillColor=none;strokeColor=none;" vertex="1" parent="1">'
                     f'<mxGeometry x="{LANE_X[lane]}" y="40" width="{BW}" height="24" as="geometry"/></mxCell>')
    for title, y0, y1 in bands:
        cells.append(f'<mxCell id="{nid()}" value="" style="rounded=0;html=1;fillColor=none;{B}'
                     f'strokeWidth=1;" vertex="1" parent="1"><mxGeometry x="20" y="{y0}" width="{W - 20}" '
                     f'height="{y1 - y0}" as="geometry"/></mxCell>')
        cells.append(f'<mxCell id="{nid()}" value="{esc("<b>" + title + "</b>")}" style="text;html=1;{B}'
                     f'align=left;fontSize=12;fillColor=none;strokeColor=none;" vertex="1" parent="1">'
                     f'<mxGeometry x="30" y="{y0 + 8}" width="700" height="24" as="geometry"/></mxCell>')
    for eid, (x, y, t, d, o, st) in boxes.items():
        dash = {"done": "", "superseded": "dashed=1;dashPattern=8 4;",
                "pending": "dashed=1;dashPattern=2 3;"}[st]
        val = esc(f"<b>{esc(t)}</b><br>{esc(d)}<br><i>{esc(o)}</i>")
        cells.append(f'<mxCell id="{eid}" value="{val}" style="rounded=1;arcSize=8;whiteSpace=wrap;html=1;'
                     f'fillColor=#FFFFFF;{B}strokeWidth=1.5;{dash}fontSize=11;" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{BW}" height="{BH}" as="geometry"/></mxCell>')
    for a, b, lab in ARROWS:
        cells.append(f'<mxCell id="{nid()}" value="{esc(lab)}" style="endArrow=block;endFill=1;html=1;{B}'
                     f'fontSize=10;labelBackgroundColor=#FFFFFF;edgeStyle=orthogonalEdgeStyle;rounded=0;" '
                     f'edge="1" parent="1" source="{a}" target="{b}"><mxGeometry relative="1" as="geometry"/>'
                     f'</mxCell>')
    # legend
    ly = height + 6
    for i, (st, lab) in enumerate((("done", "completed"), ("superseded", "superseded / stopped"),
                                   ("pending", "pending"))):
        dash = {"done": "", "superseded": "dashed=1;dashPattern=8 4;", "pending": "dashed=1;dashPattern=2 3;"}[st]
        cells.append(f'<mxCell id="{nid()}" value="{esc(lab)}" style="rounded=1;arcSize=8;html=1;'
                     f'fillColor=#FFFFFF;{B}strokeWidth=1.5;{dash}fontSize=10;" vertex="1" parent="1">'
                     f'<mxGeometry x="{40 + 190 * i}" y="{ly}" width="170" height="26" as="geometry"/></mxCell>')
    xml = ('<mxfile host="app.diagrams.net"><diagram id="timeline" name="Experiment timeline">'
           f'<mxGraphModel dx="1200" dy="900" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" '
           f'arrows="1" fold="1" page="1" pageScale="1" pageWidth="{W + 20}" pageHeight="{ly + 60}" '
           'background="#FFFFFF" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
           + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")
    (OUT / "experiment_timeline.drawio").write_text(xml)


def png(boxes, bands, height):
    W = LANE_X["cva6"] + BW + 40
    H = height + 50
    s = 1 / 100
    fig = plt.figure(figsize=(W * s, H * s))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    ax.text(40, 22, "Experiments in chronological order", fontsize=13, fontweight="bold", va="center")
    for lane, name in LANES.items():
        ax.text(LANE_X[lane] + BW / 2, 52, name, fontsize=9.5, fontweight="bold", ha="center", va="center")
    for title, y0, y1 in bands:
        ax.add_patch(Rectangle((20, y0), W - 40, y1 - y0, fill=False, lw=0.8, ec="black"))
        ax.text(30, y0 + 20, title, fontsize=9.5, fontweight="bold", va="center")
    ls = {"done": "-", "superseded": (0, (6, 3)), "pending": (0, (1.5, 2))}
    for eid, (x, y, t, d, o, st) in boxes.items():
        ax.add_patch(Rectangle((x, y), BW, BH, fill=True, fc="white", ec="black", lw=1.2,
                               linestyle=ls[st], zorder=2))
        ax.text(x + BW / 2, y + 15, t, fontsize=8.6, fontweight="bold", ha="center", va="center", zorder=3)
        ax.text(x + BW / 2, y + 34, d, fontsize=7.8, ha="center", va="center", zorder=3)
        ax.text(x + BW / 2, y + 52, o, fontsize=7.8, style="italic", ha="center", va="center", zorder=3)
    for a, b, lab in ARROWS:
        xa, ya = boxes[a][0], boxes[a][1]
        xb, yb = boxes[b][0], boxes[b][1]
        if xa == xb:      # same lane: down the left edge... keep it simple: bottom -> top
            p0, p1 = (xa + BW * 0.15, ya + BH), (xb + BW * 0.15, yb)
        elif ya == yb:    # same row: side -> side
            p0, p1 = (xa + BW, ya + BH / 2), (xb, yb + BH / 2)
        else:
            p0, p1 = (xa + BW / 2, ya + BH), (xb + BW / 2, yb)
        ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=10, lw=1,
                                     color="black", zorder=1, connectionstyle="arc3,rad=0"))
        if lab:
            ax.text((p0[0] + p1[0]) / 2 + 6, (p0[1] + p1[1]) / 2, lab, fontsize=7.2, va="center",
                    ha="left", zorder=4, bbox=dict(fc="white", ec="none", pad=0.5))
    ly = height + 12
    for i, (st, lab) in enumerate((("done", "completed"), ("superseded", "superseded / stopped"),
                                   ("pending", "pending"))):
        ax.add_patch(Rectangle((40 + 190 * i, ly), 170, 24, fill=False, ec="black", lw=1.2, linestyle=ls[st]))
        ax.text(40 + 190 * i + 85, ly + 12, lab, fontsize=8, ha="center", va="center")
    fig.savefig(OUT / "experiment_timeline.png", dpi=200, facecolor="white")
    plt.close(fig)


def main():
    boxes, bands, height = layout()
    drawio(boxes, bands, height)
    png(boxes, bands, height)
    print(f"  -> {OUT / 'experiment_timeline.drawio'}\n  -> {OUT / 'experiment_timeline.png'}")


if __name__ == "__main__":
    main()
