#!/usr/bin/env python3
"""Summarize build/<cfg>/{syn,pnr} reports into build/pd_summary.csv and a table.

Report formats differ between Genus/Innovus versions, so every number is found by a
loose pattern; a field shows "?" when its report or pattern is missing. Check the first
results against the reports by hand.
Fmax estimate = 1 / (period - worst setup slack) for register paths; for a port-to-port
worst path (the same-cycle predict path) IO_FRAC / (IO_FRAC * period - slack). Innovus areas in a 4x-scaled run are
divided by 16 (scale.txt) to give real um^2.
"""
import csv, os, re, sys
from pathlib import Path

B = Path(__file__).resolve().parent / "build"
PERIOD = float(os.environ.get("PERIOD_PS", 500))
# Share of the period that constraints.sdc leaves to a port-to-port (same-cycle) path:
# 1 - 20 % input delay - 20 % output delay - 5 % clock uncertainty.
IO_FRAC = 0.55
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
    ptxt = text(d / "power.rpt")
    pwr = num(r"Total Power:\s*([\d.]+)", ptxt)
    pint = num(r"Total Internal Power:\s*([\d.]+)", ptxt)
    psw = num(r"Total Switching Power:\s*([\d.]+)", ptxt)
    pleak = num(r"Total Leakage Power:\s*([\d.]+)", ptxt)
    # Worst setup path: port-to-port (no '/' in either pin name) or through a register.
    b = re.search(r"^Beginpoint:\s*(\S+)", tim, re.M)
    e = re.search(r"^Endpoint:\s*(\S+)", tim, re.M)
    io = bool(b and e and "/" not in b.group(1) and "/" not in e.group(1))
    # Register-to-register setup WNS: the reg2reg column of the last "Setup mode" table in
    # innovus.log (report_timing above lists only the worst paths, all port to port here).
    r2r = None
    for m in re.finditer(r"Setup mode\s*\|\s*all\s*\|\s*reg2reg\s*\|.*?WNS \(ns\):\|\s*(-?[\d.]+)\s*\|\s*(-?[\d.]+)",
                         text(d.parent / "innovus.log"), re.S):
        r2r = round(float(m.group(2)) * 1000, 1)
    f = 1.0 / scale ** 2
    return dict(pnr_core_um2=core * f if core else None, pnr_cell_um2=std * f if std else None,
                pnr_setup_slack_ps=slack, pnr_reg2reg_slack_ps=r2r, pnr_hold_slack_ps=hold, pnr_power_mw=pwr,
                pnr_internal_mw=pint, pnr_switching_mw=psw, pnr_leakage_mw=pleak,
                pnr_density=round(std / core, 3) if std and core else None,
                worst_path=(f"{b.group(1)} -> {e.group(1)}" if b and e else None), io_path=io, drc=drc,
                gds=(d / "fgshare_fixed.gds").exists())


rows = []
for cfg in ORDER + sorted(p.name for p in B.glob("*") if p.is_dir() and p.name not in ORDER):
    if not (B / cfg / "syn").is_dir():   # skip build/yosys, build/cva6_sv2v
        continue
    r = dict(cfg=cfg, period_ps=PERIOD, **genus(B / cfg / "syn"), **pnr(B / cfg / "pnr"))
    s = r["pnr_setup_slack_ps"] if r["pnr_setup_slack_ps"] is not None else r["syn_slack_ps"]
    # Port-to-port paths get IO_FRAC of the period, so the period they need is
    # delay / IO_FRAC; register paths need period - slack.
    if s is None:
        r["fmax_ghz"] = None
    elif r.get("io_path"):
        r["fmax_ghz"] = round(1000.0 * IO_FRAC / (IO_FRAC * PERIOD - s), 3)
    else:
        r["fmax_ghz"] = round(1000.0 / (PERIOD - s), 3)
    rows.append(r)
if not rows:
    sys.exit("no results under " + str(B))
with open(B / "pd_summary.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
cols = ["cfg", "syn_cells", "syn_seq", "syn_area_um2", "syn_slack_ps", "pnr_cell_um2",
        "pnr_setup_slack_ps", "pnr_hold_slack_ps", "fmax_ghz", "drc", "gds"]
fmt = lambda v: "?" if v is None else ((f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}") if isinstance(v, float) else str(v))
print("  ".join(f"{c:>10}" for c in cols))
for r in rows:
    print("  ".join(f"{fmt(r[c]):>10}" for c in cols))
print(f"-> {B/'pd_summary.csv'}")
