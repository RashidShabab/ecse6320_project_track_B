#!/usr/bin/env python3
"""Summarize build/<cfg>/{syn,pnr} reports into build/pd_summary.csv and a table.

Report formats differ between Genus/Innovus versions, so every number is found by a
loose pattern; a field shows "?" when its report or pattern is missing. Check the first
results against the reports by hand.
Fmax estimate = 1 / (period - worst setup slack). Innovus areas in a 4x-scaled run are
divided by 16 (scale.txt) to give real um^2.
"""
import csv, os, re, sys
from pathlib import Path

B = Path(__file__).resolve().parent / "build"
PERIOD = float(os.environ.get("PERIOD_PS", 500))
ORDER = ["g256", "fg256", "fgnh256", "g1024", "fg1024", "fgnh1024", "g4096", "fg4096", "fgnh4096"]


def text(p):
    return p.read_text(errors="replace") if p.exists() else ""


def num(pat, t, flags=re.M):
    m = re.search(pat, t, flags)
    return float(m.group(1)) if m else None


def genus(d):
    area = text(d / "area.rpt")
    # report_area: the design row is the first data row: "fgshare_fixed  <cells>  <cell area>  <net area>  <total>";
    # Genus 25.1 prints the parameter-suffixed name and a Module column ("fgshare_fixed_NPRED2_...  NA  <cells> ...")
    m = re.search(r"^\s*fgshare_fixed\S*\s+(?:\S+\s+)?(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", area, re.M)
    cells, cell_area = (int(m.group(1)), float(m.group(2))) if m else (None, None)
    tim = text(d / "timing.rpt")
    slack = num(r"Slack\s*:?=?\s*(-?[\d.]+)", tim)
    pwr = text(d / "power.rpt")
    # report_power total: last column of the "Subtotal"/"Total" line, in the report's unit (W or mW)
    m = re.search(r"^\s*(?:Subtotal|Total)\s+.*?([\d.]+e[-+]\d+|[\d.]+)\s*$", pwr, re.M)
    power = float(m.group(1)) if m else None
    gates = text(d / "gates.rpt")
    seq = num(r"^\s*sequential\s+(\d+)", gates)
    return dict(syn_cells=cells, syn_seq=seq, syn_area_um2=cell_area, syn_slack_ps=slack, syn_power=power)


def pnr(d):
    scale = num(r"(\d+)", text(d / "scale.txt")) or 1
    summ = text(d / "summary.rpt")
    core = num(r"Total area of Core:\s*([\d.]+)", summ)
    std = num(r"Total area of Standard cells:\s*([\d.]+)", summ)
    tim = text(d / "timing.rpt")
    slack = num(r"Slack Time\s+(-?[\d.]+)", tim)
    hold = num(r"Slack Time\s+(-?[\d.]+)", text(d / "timing_hold.rpt"))
    drc = num(r"Total Violations\s*:\s*(\d+)", text(d / "drc.rpt"))
    if drc is None and "No DRC violations" in text(d / "drc.rpt"):
        drc = 0
    pwr = num(r"Total Power:\s*([\d.]+)", text(d / "power.rpt"))
    f = 1.0 / scale ** 2
    return dict(pnr_core_um2=core * f if core else None, pnr_cell_um2=std * f if std else None,
                pnr_setup_slack_ps=slack, pnr_hold_slack_ps=hold, pnr_power_mw=pwr, drc=drc,
                gds=(d / "fgshare_fixed.gds").exists())


rows = []
for cfg in ORDER + sorted(p.name for p in B.glob("*") if p.is_dir() and p.name not in ORDER):
    if not (B / cfg).is_dir():
        continue
    r = dict(cfg=cfg, period_ps=PERIOD, **genus(B / cfg / "syn"), **pnr(B / cfg / "pnr"))
    s = r["pnr_setup_slack_ps"] if r["pnr_setup_slack_ps"] is not None else r["syn_slack_ps"]
    r["fmax_ghz"] = round(1000.0 / (PERIOD - s), 3) if s is not None else None
    rows.append(r)
if not rows:
    sys.exit("no results under " + str(B))
with open(B / "pd_summary.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
cols = ["cfg", "syn_cells", "syn_seq", "syn_area_um2", "syn_slack_ps", "pnr_cell_um2",
        "pnr_setup_slack_ps", "pnr_hold_slack_ps", "fmax_ghz", "drc", "gds"]
fmt = lambda v: "?" if v is None else (f"{v:.1f}" if isinstance(v, float) else str(v))
print("  ".join(f"{c:>10}" for c in cols))
for r in rows:
    print("  ".join(f"{fmt(r[c]):>10}" for c in cols))
print(f"-> {B/'pd_summary.csv'}")
