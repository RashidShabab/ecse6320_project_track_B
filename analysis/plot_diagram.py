#!/usr/bin/env python3
"""FilteredGshareBP datapath diagram for the report -> figures/fgshare_datapath.png.

Usage: python3 analysis/plot_diagram.py
"""
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon

from plotstyle import *  # noqa: F401,F403  (plt, STYLE, INK, INK2, SURFACE, OUT)

G_EDGE, F_EDGE = STYLE["gshare"][0], STYLE["fgshare"][0]
G_FILL, F_FILL, N_FILL = "#e3effc", "#fde9de", "#f4f4f4"


def box(ax, x, y, w, h, title, sub=None, fill=N_FILL, edge=INK2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                facecolor=fill, edgecolor=edge, linewidth=1.4))
    cy = y + h / 2 + (0.13 if sub else 0)
    ax.text(x + w / 2, cy, title, ha="center", va="center", fontsize=9.5, fontweight="bold", color=INK)
    if sub:
        ax.text(x + w / 2, y + h / 2 - 0.17, sub, ha="center", va="center", fontsize=8, color=INK2)


def arrow(ax, pts, label=None, lpos=None, color=INK2, dashed=False):
    for (x0, y0), (x1, y1) in zip(pts[:-2], pts[1:-1]):
        ax.plot([x0, x1], [y0, y1], color=color, linewidth=1.3, linestyle="--" if dashed else "-")
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=11,
                                 color=color, linewidth=1.3, linestyle="--" if dashed else "-",
                                 shrinkA=0, shrinkB=0))
    if label:
        ax.text(*lpos, label, fontsize=8, color=INK2, ha="left", va="center")


def main():
    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    ax.set_xlim(0, 10.5)
    ax.set_ylim(0, 5.3)
    ax.axis("off")
    ax.grid(False)

    # inputs
    box(ax, 0.2, 4.2, 1.3, 0.7, "PC")
    box(ax, 0.2, 2.2, 1.3, 0.8, "GHR", "H bits")
    # XOR
    ax.add_patch(plt.Circle((2.4, 2.6), 0.25, facecolor=SURFACE, edgecolor=INK2, linewidth=1.4))
    ax.text(2.4, 2.6, "⊕", ha="center", va="center", fontsize=13, color=INK)
    # tables
    box(ax, 3.2, 2.1, 2.3, 1.0, "gshare table", "G × 2-bit counters", G_FILL, G_EDGE)
    box(ax, 3.2, 3.95, 2.3, 1.0, "bias filter", "F × {last dir, run count}", F_FILL, F_EDGE)
    box(ax, 6.0, 4.05, 1.7, 0.8, "run count", "saturated?", F_FILL, F_EDGE)
    # mux (trapezoid)
    ax.add_patch(Polygon([[8.2, 2.0], [8.2, 3.6], [8.7, 3.3], [8.7, 2.3]], closed=True,
                         facecolor=N_FILL, edgecolor=INK2, linewidth=1.4))
    ax.text(8.45, 2.8, "MUX", rotation=90, ha="center", va="center", fontsize=8.5, color=INK)
    ax.text(9.0, 2.8, "taken /\nnot taken", ha="left", va="center", fontsize=9, color=INK,
            fontweight="bold")

    # wires
    arrow(ax, [(1.5, 4.55), (3.2, 4.55)], "PC bits", (1.65, 4.75))
    arrow(ax, [(2.4, 4.55), (2.4, 2.85)])
    arrow(ax, [(1.5, 2.6), (2.15, 2.6)])
    arrow(ax, [(2.65, 2.6), (3.2, 2.6)], "index", (2.62, 2.32))
    arrow(ax, [(5.5, 2.6), (8.2, 2.6)], "counter MSB", (6.2, 2.42), G_EDGE)
    arrow(ax, [(5.5, 4.45), (6.0, 4.45)], None, None, F_EDGE)
    arrow(ax, [(5.5, 4.15), (5.8, 4.15), (5.8, 3.2), (8.2, 3.2)], "last dir", (6.2, 3.38), F_EDGE)
    arrow(ax, [(6.85, 4.05), (6.85, 3.75), (8.45, 3.75), (8.45, 3.47)], "select (filtered)", (7.0, 3.92), F_EDGE)

    # history update (dashed) and commit-time training
    arrow(ax, [(9.45, 2.4), (9.45, 1.55), (0.85, 1.55), (0.85, 2.2)], None, None, INK2, dashed=True)
    ax.text(4.9, 1.7, "speculative history update: shift in the prediction (nh: filtered branches stay out); "
            "repaired on a squash", ha="center", va="bottom", fontsize=8, color=INK2)
    notes = [("At commit:", "the filter entry always updates (count repeats of the last direction, reset on a change);"),
             ("", "the gshare counter trains only if the branch was not filtered, or the filter was wrong."),
             ("Storage:", "2G + F(1 + conf) + H bits;  matched pair: gshare with N counters vs G = N/2, F = N/4, conf = 3.")]
    for i, (head, text) in enumerate(notes):
        y = 1.0 - 0.33 * i
        ax.text(0.2, y, head, fontsize=8.5, color=INK, fontweight="bold", va="center")
        ax.text(1.5, y, text, fontsize=8.5, color=INK2, va="center")

    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "fgshare_datapath.png", bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    print(f"  -> {OUT / 'fgshare_datapath.png'}")


if __name__ == "__main__":
    main()
