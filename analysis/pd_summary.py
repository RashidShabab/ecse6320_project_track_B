#!/usr/bin/env python3
"""Rebuild the ASAP7 place-and-route results from the committed archive, without Cadence tools.

Reads results/raw_pd_20261210.tar.xz (the Genus/Innovus reports and logs of the 9
configurations, run on the ECSE server), parses them with src/cva6/pd/collect.py, and writes
  results/processed/asap7_innovus.csv     the table behind report section 13.4
  figures/asap7_layout_1024.png           Figure 14, from the server's layout images
                                          figures/layout_g1024.png and layout_fg1024.png
Run from anywhere:  python3 analysis/pd_summary.py
"""
import csv
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "results" / "raw_pd_20261210.tar.xz"
COLLECT = ROOT / "src" / "cva6" / "pd" / "collect.py"
CSV_OUT = ROOT / "results" / "processed" / "asap7_innovus.csv"
FIGS = ROOT / "figures"

COLS = ["cfg", "period_ps", "syn_cells", "syn_seq", "syn_area_um2", "syn_slack_ps", "pnr_core_um2",
        "pnr_cell_um2", "pnr_density", "pnr_setup_slack_ps", "pnr_reg2reg_slack_ps", "pnr_hold_slack_ps",
        "worst_path", "io_path", "fmax_ghz", "pnr_power_mw", "pnr_internal_mw", "pnr_switching_mw",
        "pnr_leakage_mw", "drc", "gds"]


def summary():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with tarfile.open(ARCHIVE) as t:
            t.extractall(tmp, filter="data")
        # collect.py reads build/<cfg>/ next to itself
        (tmp / "pd_innovus_20261210").rename(tmp / "build")
        shutil.copy2(COLLECT, tmp / "collect.py")
        subprocess.run([sys.executable, "-I", "collect.py"], cwd=tmp, check=True, stdout=subprocess.DEVNULL)
        rows = list(csv.DictReader(open(tmp / "build" / "pd_summary.csv")))
        for r in rows:
            # The GDS files stayed on the server; the Innovus log records that each was written.
            log = (tmp / "build" / r["cfg"] / "innovus.log").read_text(errors="replace")
            r["gds"] = str("Streamout is finished!" in log)
    with open(CSV_OUT, "w", newline="") as f:
        w = csv.DictWriter(f, COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            for k in ("pnr_core_um2", "pnr_cell_um2"):
                r[k] = f"{float(r[k]):.1f}"
            for k in ("pnr_power_mw", "pnr_internal_mw", "pnr_switching_mw"):
                r[k] = f"{float(r[k]):.3f}"
            r["pnr_leakage_mw"] = f"{float(r['pnr_leakage_mw']):.5f}"
            r["syn_seq"] = str(int(float(r["syn_seq"])))
            r["drc"] = str(int(float(r["drc"])))
            w.writerow(r)
    print("wrote", CSV_OUT.relative_to(ROOT), f"({len(rows)} configurations)")


def layout_figure():
    from PIL import Image, ImageDraw, ImageFont
    ims = [Image.open(FIGS / f"layout_{c}.png").convert("RGB") for c in ("g1024", "fg1024")]
    labels = ["gshare 1K: 1,024 counters", "fgshare 1K: 512 counters + 256-entry filter"]
    w, h = ims[0].size
    gap, top = 30, 46
    out = Image.new("RGB", (2 * w + gap, h + top), "white")
    d = ImageDraw.Draw(out)
    font = ImageFont.truetype("DejaVuSans.ttf", 24)
    for i, (im, label) in enumerate(zip(ims, labels)):
        x = i * (w + gap)
        out.paste(im, (x, top))
        d.text((x + (w - d.textlength(label, font=font)) / 2, 10), label, fill="black", font=font)
    out.save(FIGS / "asap7_layout_1024.png", optimize=True)
    print("wrote", (FIGS / "asap7_layout_1024.png").relative_to(ROOT))


if __name__ == "__main__":
    summary()
    layout_figure()
