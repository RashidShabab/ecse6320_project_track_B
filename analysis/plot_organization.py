#!/usr/bin/env python3
"""Organization of the report: two columns of section groups, each a grey header box with
a one-line summary box under it. Writes figures/report_organization.png."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "figures" / "report_organization.png"

# (header, summary) per group; left column first, then right column.
COLS = [
    [("§2–§4  Question and design",
      "Rubric coverage; related work and the gap;\nthe equal-storage question; FilteredGshareBP"),
     ("§5  Methodology",
      "gem5 system; gshare port; 13 workloads with\npredicted outcomes; metrics; correctness checks"),
     ("§6–§8  Validating the setup",
      "Nine existing predictors; table size;\nmisprediction cost (pipeline depth, ROB)")],
    [("§9–§11  Main experiment",
      "Filtered gshare vs gshare at equal storage;\nmechanism; nh; history length; cause check"),
     ("§12–§13  Hardware",
      "RTL and verification; CVA6 integration;\nASAP7 synthesis and layout; vs CVA6's BHT"),
     ("§14–§19  Discussion and outlook",
      "Anomalies; limitations; next steps;\nreproducibility; conclusion; AI use")],
]

BW, HH, SH, GAP_IN, GAP_OUT, GAP_COL = 3.9, 0.32, 0.56, 0.04, 0.12, 0.22
nrows = max(len(c) for c in COLS)
H = nrows * (HH + GAP_IN + SH) + (nrows - 1) * GAP_OUT
W = 2 * BW + GAP_COL

fig, ax = plt.subplots(figsize=(W, H))
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")


def box(x, y, h, text, header):
    ax.add_patch(FancyBboxPatch((x, y), BW, h, boxstyle="round,pad=0,rounding_size=0.05",
                                facecolor="#e6e6e6" if header else "white",
                                edgecolor="black", linewidth=0.9))
    ax.text(x + 0.12, y + h / 2, text, va="center", ha="left", fontsize=10 if header else 9,
            fontweight="bold" if header else "normal", linespacing=1.35)


for c, groups in enumerate(COLS):
    x = c * (BW + GAP_COL)
    y = H
    for hdr, summ in groups:
        y -= HH
        box(x, y, HH, hdr, True)
        y -= GAP_IN + SH
        box(x, y, SH, summ, False)
        y -= GAP_OUT

fig.subplots_adjust(0.005, 0.005, 0.995, 0.995)
fig.savefig(OUT, dpi=200)
print("wrote", OUT)
