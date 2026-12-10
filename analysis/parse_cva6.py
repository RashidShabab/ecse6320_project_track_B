#!/usr/bin/env python3
"""results/raw/cva6/<config>-<workload>/out.txt -> results/processed/cva6.csv

One row per CVA6 run: ROI counters printed by src/cva6/sw/common/cva6_rt.c, the checksum
compared with QEMU (src/workloads/build/expected.txt), and the predictor's storage.
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results/raw/cva6"
OUT = ROOT / "results/processed/cva6.csv"
EXPECTED = ROOT / "src/workloads/build/expected.txt"

ROI = re.compile(r"^ROI (.*)$", re.M)
CHK = re.compile(r"checksum=(\d+)")
CFG = re.compile(r"^(cva6bht|gshare|fgshare-nh|fgshare)(?:-(\d+))?-(\w+)$")


def storage(bp, n):
    """Conditional-predictor bits. CVA6's BHT: 128 entries x (valid + 2-bit counter)."""
    if bp == "cva6bht":
        return 128 * 3
    h = n.bit_length() - 1
    if bp == "gshare":
        return 2 * n + h
    return 2 * (n // 2) + 4 * (n // 4) + h   # N/2 counters + N/4 filter entries x (1 + 3)


def main():
    expected = {}
    for line in EXPECTED.read_text().splitlines():
        name, rest = line.split(" ", 1)
        expected[name] = CHK.search(rest).group(1)
    rows = []
    for d in sorted(RAW.iterdir()):
        m = CFG.match(d.name)
        f = d / "out.txt"
        if not m or not f.exists():
            continue
        bp, n, wl = m.group(1), int(m.group(2) or 0), m.group(3)
        text = f.read_text(errors="replace")
        roi = ROI.search(text)
        if "*** SUCCESS ***" not in text or not roi or not CHK.search(text[roi.end():]):
            print("incomplete:", d.name)
            continue
        kv = {k: int(v) for k, v in (t.split("=") for t in roi.group(1).split())}
        chk = CHK.search(text[roi.end():])
        ok = chk is not None and chk.group(1) == expected.get(wl)
        if not ok:
            print("CHECKSUM MISMATCH:", d.name)
        ins, cond = kv["instret"], kv["cond"]
        rows.append({
            "run": d.name, "bp": bp, "budget": n, "workload": wl,
            "checksum": "ok" if ok else "BAD",
            "insts": ins, "cycles": kv["cycles"], "ipc": ins / kv["cycles"],
            "cond_branches": cond, "cond_mispred": kv["cond_mis"],
            "cond_mpki": 1000 * kv["cond_mis"] / ins,
            "cond_accuracy": 1 - kv["cond_mis"] / cond if cond else 1.0,
            "all_mispred": kv["all_mis"],
            "filtered_frac": kv["filtered"] / cond if cond else 0.0,
            "filter_mispred": kv["filter_mis"],
            "desync": kv["desync"],
            "storage_bits": storage(bp, n),
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    bad = sum(r["checksum"] != "ok" for r in rows)
    desync = sum(r["desync"] for r in rows)
    print(f"{len(rows)} runs -> {OUT.relative_to(ROOT)}; checksum mismatches: {bad}; "
          f"total desync events: {desync}")


if __name__ == "__main__":
    main()
