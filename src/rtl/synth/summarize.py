#!/usr/bin/env python3
"""Collect build/synth/*.json / *.ltp into build/synth_summary.csv and print a table."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
O = ROOT / "build" / "synth"


def configs():
    for line in (ROOT / "configs.txt").read_text().splitlines():
        f = line.split()
        if f and not f[0].startswith("#") and f[0] != "edge2":
            name, G, F, H, C, I = f[0], *map(int, f[1:6])
            yield name, dict(G=G, F=F, H=H, C=C, INH=I, bits=2 * G + F * (1 + C) + H)


def design_stats(path):
    d = json.loads(path.read_text())
    st = d.get("design") or next(iter(d["modules"].values()))
    by_type = st.get("num_cells_by_type", {})
    return st, by_type


def depth(path):
    m = re.search(r"length=(\d+)", path.read_text()) if path.exists() else None
    return int(m.group(1)) if m else ""


rows = []
for name, c in configs():
    row = {"config": name, **c}
    g = O / f"generic-{name}.json"
    if g.exists():
        st, t = design_stats(g)
        row["gen_cells"] = st.get("num_cells", "")
        row["gen_ffs"] = sum(v for k, v in t.items() if "DFF" in k.upper())
        row["gen_transistors"] = st.get("estimated_num_transistors", "")
        row["gen_depth"] = depth(O / f"generic-{name}.ltp")
    x = O / f"xc7-{name}.json"
    if x.exists():
        st, t = design_stats(x)
        row["xc7_lut"] = sum(v for k, v in t.items() if re.fullmatch(r"LUT\d", k))
        row["xc7_ff"] = sum(v for k, v in t.items() if re.fullmatch(r"FD[CPRSE]+", k))
        row["xc7_lutram"] = sum(v for k, v in t.items() if k.startswith("RAM"))
        row["xc7_mux"] = sum(v for k, v in t.items() if k.startswith("MUXF"))
        row["xc7_carry"] = sum(v for k, v in t.items() if k.startswith("CARRY"))
        row["xc7_depth"] = depth(O / f"xc7-{name}.ltp")
    rows.append(row)

cols = sorted({k for r in rows for k in r}, key=lambda k: list(rows[0]).index(k)
              if k in rows[0] else 99)
out = ROOT / "build" / "synth_summary.csv"
with out.open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)
print(" ".join(f"{c:>15}" for c in cols))
for r in rows:
    print(" ".join(f"{str(r.get(c, '')):>15}" for c in cols))
print(f"-> {out}")
