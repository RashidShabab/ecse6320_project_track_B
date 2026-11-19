#!/usr/bin/env python3
"""Collect the region-of-interest metrics from every run of an experiment into one CSV.

Uses the FIRST stats dump in each stats.txt: the workloads call m5 reset_stats at the
start of their kernel and dump_stats at the end, so that dump covers only the kernel.

Usage: scripts/parse_stats.py <experiment>   -> results/<experiment>.csv
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEGIN = "---------- Begin Simulation Statistics ----------"
END = "---------- End Simulation Statistics   ----------"


def first_dump(path):
    stats, inside = {}, False
    for line in path.read_text().splitlines():
        if line.startswith(BEGIN):
            inside = True
            continue
        if line.startswith(END):
            break
        if inside and line and not line.startswith("-"):
            f = line.split()
            if len(f) >= 2:
                try:
                    stats[f[0]] = float(f[1])
                except ValueError:
                    pass
    return stats


def get(stats, suffix, default=0.0):
    """Value of the single stat whose name ends with `suffix` (core-level names vary
    between gem5 configs, e.g. board.processor.cores.core.<...>)."""
    hits = [v for k, v in stats.items() if k.endswith(suffix)]
    return hits[0] if hits else default


def metrics(stats):
    # All branch counts are COMMITTED (correct-path) counts. branchPred.condPredicted
    # also counts wrong-path lookups, so it is reported separately as a wrong-path proxy.
    insts = get(stats, "core.commitStats0.numInsts") or get(stats, "simInsts")
    cycles = get(stats, "core.numCycles")
    cond = get(stats, "branchPred.committed_0::DirectCond")
    cond_wrong = get(stats, "branchPred.mispredicted_0::DirectCond")
    all_br = get(stats, "branchPred.committed_0::total")
    all_wrong = get(stats, "branchPred.mispredicted_0::total")
    ind_wrong = (get(stats, "branchPred.mispredicted_0::IndirectUncond")
                 + get(stats, "branchPred.mispredicted_0::IndirectCond")
                 + get(stats, "branchPred.mispredicted_0::CallIndirect"))
    lookups = get(stats, "branchPred.lookups_0::total")
    return {
        "insts": insts,
        "cycles": cycles,
        "ipc": insts / cycles if cycles else 0,
        "cond_branches": cond,
        "cond_mispred": cond_wrong,
        "cond_accuracy": 1 - cond_wrong / cond if cond else 0,
        "cond_mpki": 1000 * cond_wrong / insts if insts else 0,
        "branches": all_br,
        "mispred": all_wrong,
        "mpki": 1000 * all_wrong / insts if insts else 0,
        "indirect_mispred": ind_wrong,
        "btb_hit_ratio": get(stats, "branchPred.BTBHitRatio"),
        # wrong-path proxy: predictor lookups per committed branch (1.0 = no wrong path)
        "lookups_per_branch": lookups / all_br if all_br else 0,
        "squash_cycles": get(stats, "rename.squashCycles"),
        "l1d_miss": get(stats, "l1d-cache-0.overallMisses::total"),
        "l1i_miss": get(stats, "l1i-cache-0.overallMisses::total"),
        "l2_miss": get(stats, "l2-cache-0.overallMisses::total"),
    }


def expected_checksums():
    exp = {}
    f = ROOT / "workloads" / "build" / "expected.txt"
    if f.exists():
        for line in f.read_text().splitlines():
            name, _, out = line.partition(" ")
            exp[name] = out.strip()
    return exp


def checksum_ok(run_dir, workload, expected):
    """The workload's printed checksum under gem5 must equal its QEMU output."""
    out = (run_dir / "simout.txt")
    if workload not in expected or not out.exists():
        return "unknown"
    return "ok" if expected[workload] in out.read_text() else "MISMATCH"


def main():
    exp = sys.argv[1]
    rows = []
    expected = expected_checksums()
    for run in sorted((ROOT / "results" / "raw" / exp).iterdir()):
        st = run / "stats.txt"
        if not st.exists() or st.stat().st_size == 0:
            print(f"missing: {run.name}", file=sys.stderr)
            continue
        # run names are <bp>[-e<entries>][-d<extra>][-rob<n>]-<workload>
        parts = run.name.split("-")
        bp, wl = parts[0], parts[-1]
        knobs = "-".join(parts[1:-1])
        ok = checksum_ok(run, wl, expected)
        if ok != "ok":
            print(f"checksum {ok}: {run.name}", file=sys.stderr)
        rows.append({"run": run.name, "bp": bp, "knobs": knobs, "workload": wl,
                     "checksum": ok, **metrics(first_dump(st))})
    out = ROOT / "results" / f"{exp}.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} runs -> {out}")


if __name__ == "__main__":
    main()
