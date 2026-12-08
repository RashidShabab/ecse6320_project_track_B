#!/usr/bin/env python3
"""Collect the region-of-interest metrics from every run of an experiment into one CSV.

Uses the FIRST stats dump in each stats.txt: the workloads call m5 reset_stats at the
start of their kernel and dump_stats at the end, so that dump covers only the kernel.

Usage: analysis/parse_stats.py <experiment>   -> results/processed/<experiment>.csv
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


def log2(n):
    return int(n).bit_length() - 1


def predictor_params(run_dir):
    """key=value pairs of the conditional predictor's section in config.ini."""
    params, inside = {}, False
    cfg = run_dir / "config.ini"
    if not cfg.exists():
        return params
    for line in cfg.read_text().splitlines():
        if line.startswith("["):
            inside = line.endswith(".branchPred.conditionalBranchPred]")
            continue
        if inside and "=" in line:
            k, _, v = line.partition("=")
            params[k] = v
    return params


# Published budgets of gem5's fixed-size predictors (bits). TAGE and L-TAGE have
# no stated budget in gem5, so they are left blank.
FIXED_BITS = {"TAGE_SC_L_8KB": 8 * 8192, "TAGE_SC_L_64KB": 64 * 8192}


def storage_bits(p):
    """Predictor storage in bits (tables + history registers), the hardware-cost proxy.
    Counts the direction predictor only; BTB, RAS and indirect predictor are shared."""
    t = p.get("type", "")
    n = lambda k: int(p[k])
    if t == "LocalBP":  # localPredictorSize is already in bits
        return n("localPredictorSize")
    if t == "GshareBP":
        hist = n("global_history_bits") or log2(n("global_predictor_size"))
        return n("global_predictor_size") * n("global_counter_bits") + hist
    if t == "FilteredGshareBP":
        hist = n("global_history_bits") or log2(n("global_predictor_size"))
        return (n("global_predictor_size") * n("global_counter_bits")
                + n("filter_size") * (1 + n("filter_conf_bits")) + hist)
    if t == "TournamentBP":
        return (n("localPredictorSize") * n("localCtrBits")
                + n("localHistoryTableSize") * log2(n("localPredictorSize"))
                + n("globalPredictorSize") * n("globalCtrBits")
                + n("choicePredictorSize") * n("choiceCtrBits")
                + log2(n("globalPredictorSize")))
    if t == "BiModeBP":  # taken + not-taken direction tables, plus the choice table
        return (2 * n("globalPredictorSize") * n("globalCtrBits")
                + n("choicePredictorSize") * n("choiceCtrBits")
                + log2(n("globalPredictorSize")))
    if t.startswith("MultiperspectivePerceptron") and "budgetbits" in p:
        return n("budgetbits")
    return FIXED_BITS.get(t, "")


def filter_metrics(stats):
    """FilteredGshareBP's own counters (empty for other predictors)."""
    committed = get(stats, "filter.committed", None)
    if committed is None:
        return {"filtered_frac": "", "filter_mispred": "", "gshare_mispred": "",
                "gshare_updates": ""}
    filtered = get(stats, "filter.committedFiltered")
    return {
        "filtered_frac": filtered / committed if committed else 0,
        "filter_mispred": get(stats, "filter.filteredMispred"),
        "gshare_mispred": get(stats, "filter.gshareMispred"),
        "gshare_updates": get(stats, "filter.gshareUpdates"),
    }


def expected_checksums():
    exp = {}
    f = ROOT / "src" / "workloads" / "build" / "expected.txt"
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
        # run names are <bp>[-e<entries>][-h<hist>][-f<filter>][-c<conf>][-nh]
        # [-d<extra>][-rob<n>]-<workload>
        parts = run.name.split("-")
        bp, wl = parts[0], parts[-1]
        knobs = "-".join(parts[1:-1])
        ok = checksum_ok(run, wl, expected)
        if ok != "ok":
            print(f"checksum {ok}: {run.name}", file=sys.stderr)
        stats = first_dump(st)
        rows.append({"run": run.name, "bp": bp, "knobs": knobs, "workload": wl,
                     "checksum": ok, **metrics(stats),
                     "storage_bits": storage_bits(predictor_params(run)),
                     **filter_metrics(stats)})
    out = ROOT / "results" / "processed" / f"{exp}.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} runs -> {out}")


if __name__ == "__main__":
    main()
