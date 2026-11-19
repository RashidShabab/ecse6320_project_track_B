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
WL = ROOT / "workloads" / "build"

# Workload variants, built by workloads/Makefile as build/<name>.gem5 with their
# arguments compiled in (gem5 v26 SE mode corrupts argv; see workloads/bench.h).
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
    "size": [dict(bp=["bimodal", "tournament", "bimode"],
                  entries=[256, 1024, 4096, 16384, 65536], wl=ALL)],
    # Misprediction penalty: deeper front end and bigger window.
    "penalty": [dict(bp=["bimodal", "tagescl64"], extra=[0, 4, 8, 16], wl=ALL),
                dict(bp=["bimodal", "tagescl64"], rob=[64, 128, 256, 512], wl=ALL)],
}


def run_name(cfg):
    parts = [cfg["bp"]]
    if "entries" in cfg: parts.append(f"e{cfg['entries']}")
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
    cmd = [str(GEM5), "-r", "-e", "-d", str(outdir), str(ROOT / "configs" / "bp_se.py"),
           "--bp", cfg["bp"], "--binary", str(WL / f"{cfg['wl']}.gem5")]
    if "entries" in cfg: cmd += ["--entries", str(cfg["entries"])]
    if "extra" in cfg: cmd += ["--extra-frontend-delay", str(cfg["extra"])]
    if "rob" in cfg: cmd += ["--rob", str(cfg["rob"])]
    return cmd


def run_one(cfg, exp, dry):
    outdir = ROOT / "results" / "raw" / exp / run_name(cfg)
    if (outdir / "stats.txt").exists() and (outdir / "stats.txt").stat().st_size > 0:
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
