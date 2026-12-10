#!/usr/bin/env python3
"""Run the workloads on the CVA6 Verilator model (src/cva6) for a predictor matrix.

    python3 scripts/run_cva6.py [-j N] [--dry-run] [--only REGEX]

Each run goes to results/raw/cva6/<config>-<workload>/out.txt and is skipped when that
file already ends in SUCCESS (resumable). The model is CVA6 with the fgshare patch,
built with +define+FGSHARE_BP (src/cva6/README.md); +bp_mode=0 keeps CVA6's own BHT.

Configurations mirror the gem5 `filter` experiment at equal storage (budgets 256, 1K
and 4K counters; ptrchase and the 16K budget are left out to keep run time down): for each budget
(gshare with N counters, H = log2 N history bits) the filtered predictor gets N/2
counters and N/4 filter entries with 3-bit confidence, with filtered branches in the
history (fgshare) or kept out of it (fgshare-nh).
"""
import argparse
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# CVA6_BP: the patched CVA6 checkout with the Verilator model built (src/cva6/README.md).
# CROSS: prefix of the bare-metal RISC-V toolchain (same as src/cva6/sw/Makefile).
CVA6 = Path(os.environ.get("CVA6_BP", Path.home() / "cva6-bp"))
SIM = CVA6 / "work-ver/Variane_testharness"
ELF_DIR = ROOT / "src/cva6/sw/build"
OUT = ROOT / "results/raw/cva6"
NM = os.environ.get("CROSS", "riscv-none-elf-") + "nm"
# Preloaded into the simulator: skips C++ static destructors, which avoids a libfesvr
# double free at exit. Built from src/cva6/tools/noatexit.c on first use.
PRELOAD = ELF_DIR / "noatexit.so"

# ptrchase (memory-bound, ~0 mispredictions, slowest to simulate) is left out on CVA6.
# Short runs first, so a broken configuration shows up early.
ORDER = ["sorted", "random", "biased", "bfs", "correlated", "pattern4", "pattern8",
         "pattern16", "pattern32", "pattern64", "sort", "interp"]


def configs():
    cfg = {"cva6bht": {"bp_mode": 0}}
    for glog in (8, 10, 12):      # 256 / 1K / 4K counters (16K left out: few static branches)
        n = 1 << glog
        cfg[f"gshare-{n}"] = {"bp_mode": 1, "bp_glog": glog, "bp_hist": glog, "bp_fen": 0}
        for name, inh in (("fgshare", 1), ("fgshare-nh", 0)):
            cfg[f"{name}-{n}"] = {"bp_mode": 1, "bp_glog": glog - 1, "bp_hist": glog, "bp_fen": 1,
                                  "bp_flog": glog - 2, "bp_conf": 3, "bp_inhist": inh}
    return cfg


def done(d):
    """Finished = the program printed its ROI counters and checksum and exited 0.
    "*** SUCCESS ***" alone is not enough: the testbench also prints it when the
    simulator is killed (its SIGTERM handler ends the run with exit code 0)."""
    f = d / "out.txt"
    if not f.exists():
        return False
    t = f.read_text(errors="replace")
    return "*** SUCCESS ***" in t and "\nROI " in t and "checksum=" in t


def run(name, args, wl):
    d = OUT / f"{name}-{wl}"
    if done(d):
        return f"skip {d.name}"
    d.mkdir(parents=True, exist_ok=True)
    elf = ELF_DIR / f"{wl}.elf"
    tohost = next(l.split()[0] for l in subprocess.run([NM, "-B", elf], capture_output=True,
                  text=True, check=True).stdout.splitlines() if l.endswith(" tohost"))
    cmd = [str(SIM), "+rvfi_trace=0", "+time_out=400000000", f"+elf_file={elf}",
           f"+tohost_addr={tohost}"] + [f"+{k}={v}" for k, v in args.items()] + [str(elf)]
    env = dict(os.environ, LD_PRELOAD=str(PRELOAD))
    with open(d / "out.txt", "w") as f:
        f.write("CMD " + " ".join(cmd) + "\n")
        f.flush()
        p = subprocess.run(cmd, cwd=d, stdout=f, stderr=subprocess.STDOUT, env=env)
    (d / "trace_rvfi_hart_00.dasm").unlink(missing_ok=True)
    return f"{'ok  ' if done(d) else 'FAIL'} {d.name} (exit {p.returncode})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-j", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default="", help="regex on <config>-<workload>")
    a = ap.parse_args()
    jobs = [(n, c, w) for w in ORDER for n, c in configs().items()
            if re.search(a.only, f"{n}-{w}")]
    if a.dry_run:
        for n, c, w in jobs:
            print(f"{n}-{w}", c)
        print(len(jobs), "runs")
        return
    if not SIM.exists():
        sys.exit(f"no model at {SIM}; build it first (src/cva6/README.md)")
    if not PRELOAD.exists():
        subprocess.run(["cc", "-shared", "-fPIC", "-O2", "-o", str(PRELOAD),
                        str(ROOT / "src/cva6/tools/noatexit.c")], check=True)
    with ThreadPoolExecutor(a.j) as ex:
        futs = [ex.submit(run, *j) for j in jobs]
        for k, f in enumerate(as_completed(futs), 1):
            print(f"[{k}/{len(jobs)}] {f.result()}", flush=True)


if __name__ == "__main__":
    main()
