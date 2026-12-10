#!/usr/bin/env python3
"""Summarize build/yosys/<cfg>/{stat.txt,ltp.txt} (yosys_asap7.sh) into a table and
results/processed/asap7_yosys.csv.

Columns: storage bits (the sweep's budget), ASAP7 cells, total and sequential cell area
(um^2, from the .lib areas: real, not 4x-scaled), and critical paths from sta.py (ps,
no wires): in_out = the predict path pred_pc -> pred_taken, reg_reg, in_reg, reg_out;
"worst" is the largest of them and GHz = 1 / worst (an upper bound on the clock).
Logic depth from `ltp` is kept in the CSV but counts ABC's buffers, so it is not
comparable between configurations. Area here is cell area only: no placement
utilization, wires or clock tree.

A second table, results/processed/asap7_cva6_bp.csv, covers synth_cva6_bp.sh: CVA6's own
BHT (128 x 2-bit, as configured in cv64a6_imafdc_sv39) and each predictor as integrated in
CVA6 (bp_<cfg> = fgshare_bp: the 32-entry in-flight branch queue plus the same core).
There the "vs" column compares with CVA6's BHT, and "integr." is the extra area over the
bare core of the same name (mostly the queue). For the BHT the predict path is vpc -> taken.
"""
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = HERE / "build" / "yosys"
OUT = HERE.parents[2] / "results" / "processed" / "asap7_yosys.csv"
# name: (predictor, budget in gshare counters, storage bits) -- as in the sweep
CFGS = {
    "g256": ("gshare", 256, 520), "fg256": ("fgshare", 256, 520), "fgnh256": ("fgshare-nh", 256, 520),
    "g1024": ("gshare", 1024, 2058), "fg1024": ("fgshare", 1024, 2058), "fgnh1024": ("fgshare-nh", 1024, 2058),
    "g4096": ("gshare", 4096, 8204), "fg4096": ("fgshare", 4096, 8204), "fgnh4096": ("fgshare-nh", 4096, 8204),
}

OUT_CVA6 = HERE.parents[2] / "results" / "processed" / "asap7_cva6_bp.csv"
CVA6_CFGS = {"bht": ("cva6-bht", 128, 384)}
CVA6_CFGS.update({"bp_" + k: v for k, v in CFGS.items()})


def grab(pat, text, cast=float):
    m = re.search(pat, text)
    return cast(m.group(1)) if m else None


def sta(name):
    """Critical paths (ps) from sta.py; netlist.json is made from netlist.v if missing."""
    import json, os, subprocess
    d = B / name
    libs = sorted(str(p) for p in Path(os.environ["ASAP7_ROOT"]).glob("LIB/NLDM/*_RVT_TT_*.lib"))
    if not (d / "netlist.json").exists():
        reads = " ".join(f"read_liberty -lib -ignore_miss_func {l};" for l in libs)
        yosys = os.environ.get("YOSYS", "yosys")
        subprocess.run([yosys, "-q", "-p", f"{reads} read_verilog {d}/netlist.v; hierarchy -auto-top;"
                        f" write_json {d}/netlist.json"], check=True, cwd=HERE)
    r = json.loads(subprocess.run(["python3", str(HERE / "sta.py"), str(d / "netlist.json"), *libs],
                                  capture_output=True, text=True, check=True).stdout)
    return {"in_out_ps": r.get("in->out"), "reg_reg_ps": r.get("reg->reg"),
            "in_reg_ps": r.get("in->reg"), "reg_out_ps": r.get("reg->out")}


def collect(cfgs):
    rows = []
    for name, (bp, budget, bits) in cfgs.items():
        st = (B / name / "stat.txt")
        if not st.exists():
            continue
        s = st.read_text()
        ltp = (B / name / "ltp.txt").read_text() if (B / name / "ltp.txt").exists() else ""
        rows.append(dict(
            config=name, bp=bp, budget=budget, storage_bits=bits,
            cells=grab(r"(\d+)\s+[\d.Ee+]+\s+cells\b", s, int) or grab(r"Number of cells:\s*(\d+)", s, int),
            area_um2=grab(r"Chip area for module .*?:\s*([\d.]+)", s),
            seq_area_um2=grab(r"used for sequential elements:\s*([\d.]+)", s),
            flipflops=sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+[\d.Ee+]+\s+DFF\S+", s, re.M)),
            depth=grab(r"Longest topological path .*?\(length=(\d+)\)", ltp, int),
            **sta(name),
        ))
    return rows


def write(rows, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def worst(r):
    return max(v for k, v in r.items() if k.endswith("_ps") and v is not None)


def show(rows, base_of, extra=None):
    print(f"{'config':<12}{'bits':>7}{'cells':>8}{'FFs':>7}{'area um2':>10}{'seq %':>7}{'vs':>9}"
          + (f"{'integr.':>9}" if extra else "") + f"{'pred ps':>9}{'reg-reg':>9}{'worst':>8}{'GHz':>6}")
    for r in rows:
        base = base_of(r)
        rel = f"{100 * (r['area_um2'] / base['area_um2'] - 1):+.1f}%" if base and r["area_um2"] else "-"
        seq = f"{100 * r['seq_area_um2'] / r['area_um2']:.0f}" if r["area_um2"] and r["seq_area_um2"] else "-"
        line = (f"{r['config']:<12}{r['storage_bits']:>7}{r['cells'] or '-':>8}{r['flipflops']:>7}"
                f"{r['area_um2'] or 0:>10.1f}{seq:>7}{rel:>9}")
        if extra:
            line += f"{extra(r):>9}"
        print(line + f"{r['in_out_ps']:>9.0f}{r['reg_reg_ps']:>9.0f}{worst(r):>8.0f}{1000 / worst(r):>6.2f}")


rows = collect(CFGS)
if rows:
    write(rows, OUT)
    g = {r["budget"]: r for r in rows if r["bp"] == "gshare"}
    print("bare predictor cores (vs = gshare of the same budget)")
    show(rows, lambda r: g.get(r["budget"]))
    print(f"-> {OUT}\n")
core = {r["config"]: r for r in rows}
rows2 = collect(CVA6_CFGS)
if rows2:
    write(rows2, OUT_CVA6)
    bht = next((r for r in rows2 if r["config"] == "bht"), None)

    def integr(r):
        c = core.get(r["config"][3:]) if r["config"].startswith("bp_") else None
        return f"+{r['area_um2'] - c['area_um2']:.0f}" if c else "-"
    print("as integrated in CVA6 (vs = CVA6's BHT; integr. = um2 over the bare core)")
    show(rows2, lambda r: bht if r is not bht else None, integr)
    print(f"-> {OUT_CVA6}")
if not rows and not rows2:
    raise SystemExit(f"no results in {B}")
