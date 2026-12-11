#!/usr/bin/env python3
"""Run a matrix of (predictor x workload x knob) gem5 simulations in parallel.

Each run writes to results/raw/<experiment>/<run-name>/ (stats.txt, config.ini,
simout, simerr). Runs whose stats.txt already exists are skipped, so an interrupted
sweep can be resumed by re-running the same command.

Usage:
  scripts/run_matrix.py <experiment> [-j N] [--dry-run]
Experiments are defined in EXPERIMENTS below.
"""
import argparse
import itertools
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEM5 = Path(os.environ.get("GEM5", Path.home() / "gem5" / "build" / "RISCV" / "gem5.opt"))
WL = ROOT / "src" / "workloads" / "build"

# Workload variants, built by src/workloads/Makefile as build/<name>.gem5 with their
# arguments compiled in (gem5 v26 SE mode corrupts argv; see src/workloads/bench.h).
WORKLOADS = ["sorted", "random", "biased", "correlated", "pattern4", "pattern8",
             "pattern16", "pattern32", "pattern64", "interp", "sort", "bfs", "ptrchase"]

ALL = WORKLOADS

# Each experiment is a list of dicts of option lists; the cross product of each dict is run.
EXPERIMENTS = {
    # Quick end-to-end check: one predictor, every workload.
    "smoke": [dict(bp=["tournament"], wl=ALL)],
    # Existing gem5 predictors at their default sizes.
    "compare": [dict(bp=["bimodal", "gshare", "tournament", "bimode", "tage", "ltage",
                         "tagescl8", "tagescl64", "mpp8"], wl=ALL)],
    # Table-size sweep for the table-based predictors.
    "size": [dict(bp=["bimodal", "tournament", "bimode", "gshare"],
                  entries=[256, 1024, 4096, 16384, 65536], wl=ALL)],
    # Main experiment: filtered gshare vs. gshare at equal storage.
    # gshare eN (2N bits) vs. fgshare e(N/2) = N/2 counters + N/4 filter entries x 4 bits.
    "filter": [
        dict(bp=["gshare"], entries=[256, 1024, 4096, 16384], wl=ALL),
        dict(bp=["fgshare"], entries=[128, 512, 2048, 8192], wl=ALL),
        # biased branches also kept out of the global history
        dict(bp=["fgshare"], entries=[128, 512, 2048, 8192], nohist=[1], wl=ALL),
        # regression check: no filter, same history -> must equal gshare-e2048 exactly
        dict(bp=["fgshare"], entries=[2048], filt=[0], hist=[11], wl=ALL),
        # confidence threshold (3 bits is the default above)
        dict(bp=["fgshare"], entries=[512], conf=[1, 2, 4, 5], wl=ALL),
        # smaller filters (under budget) at the 1K-counter budget
        dict(bp=["fgshare"], entries=[512], filt=[32, 64, 128], wl=ALL),
    ],
    # gshare history-length sweep at 2048 counters (tests the dilution explanation).
    "hist": [dict(bp=["gshare"], entries=[2048], hist=[1, 2, 4, 6, 8, 11, 14, 18, 24],
                  wl=["correlated", "bfs", "sort", "interp", "biased", "pattern8",
                      "pattern16"])],
    # Misprediction penalty: deeper front end and bigger window.
    "penalty": [dict(bp=["bimodal", "tagescl64"], extra=[0, 4, 8, 16], wl=ALL),
                dict(bp=["bimodal", "tagescl64"], rob=[64, 128, 256, 512], wl=ALL)],
}


def run_name(cfg):
    parts = [cfg["bp"]]
    if "entries" in cfg: parts.append(f"e{cfg['entries']}")
    if "hist" in cfg: parts.append(f"h{cfg['hist']}")
    if "filt" in cfg: parts.append(f"f{cfg['filt']}")
    if "conf" in cfg: parts.append(f"c{cfg['conf']}")
    if cfg.get("nohist"): parts.append("nh")
    if "extra" in cfg: parts.append(f"d{cfg['extra']}")
    if "rob" in cfg: parts.append(f"rob{cfg['rob']}")
    parts.append(cfg["wl"])
    return "-".join(parts)


def expand(spec):
    for block in spec:
        keys = list(block)
        for vals in itertools.product(*(block[k] for k in keys)):
            yield dict(zip(keys, vals))


def command(cfg, outdir):
    cmd = [str(GEM5), "-r", "-e", "-d", str(outdir), str(ROOT / "src" / "gem5" / "bp_se.py"),
           "--bp", cfg["bp"], "--binary", str(WL / f"{cfg['wl']}.gem5")]
    if "entries" in cfg: cmd += ["--entries", str(cfg["entries"])]
    if "hist" in cfg: cmd += ["--hist", str(cfg["hist"])]
    if "filt" in cfg: cmd += ["--filter-entries", str(cfg["filt"])]
    if "conf" in cfg: cmd += ["--filter-conf", str(cfg["conf"])]
    if cfg.get("nohist"): cmd += ["--filtered-out-of-history"]
    if "extra" in cfg: cmd += ["--extra-frontend-delay", str(cfg["extra"])]
    if "rob" in cfg: cmd += ["--rob", str(cfg["rob"])]
    return cmd


def finished(outdir, wl):
    """A run counts as done only if gem5 exited normally, wrote statistics and the workload
    printed its QEMU checksum (build/expected.txt); anything else is run again."""
    stats, out = outdir / "stats.txt", outdir / "simout.txt"
    if not (stats.exists() and stats.stat().st_size > 0 and out.exists()):
        return False
    text = out.read_text(errors="replace")
    if "Exited at tick" not in text:
        return False
    expected = WL / "expected.txt"
    if expected.exists():
        for line in expected.read_text().splitlines():
            name, _, checksum = line.partition(" ")
            if name == wl:
                return checksum.strip() in text
    return True


def run_one(cfg, exp, dry):
    outdir = ROOT / "results" / "raw" / exp / run_name(cfg)
    if finished(outdir, cfg["wl"]):
        return f"skip {outdir.name}"
    cmd = command(cfg, outdir)
    if dry:
        return " ".join(cmd)
    outdir.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(cmd, cwd=ROOT)
    return f"{'ok  ' if r.returncode == 0 else 'FAIL'} {outdir.name}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("experiment", choices=EXPERIMENTS)
    ap.add_argument("-j", type=int, default=14)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfgs = list(expand(EXPERIMENTS[a.experiment]))
    print(f"{len(cfgs)} runs", flush=True)
    with ThreadPoolExecutor(a.j) as ex:
        for msg in ex.map(lambda c: run_one(c, a.experiment, a.dry_run), cfgs):
            print(msg, flush=True)


if __name__ == "__main__":
    sys.exit(main())
