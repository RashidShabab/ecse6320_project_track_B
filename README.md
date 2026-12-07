# Filtering biased branches out of gshare (gem5, RISC-V)

ECSE 6320 Track B, Topic 4 (gem5-based branch prediction and speculation).
Rashid Shabab.

**Question.** At a fixed predictor storage budget, does it pay to spend part of the
budget on a small per-PC *bias filter*, so that strongly biased branches stop
training (and aliasing in) the gshare pattern table?

What this repository contains:
- a port of gem5's `GshareBP` to the gem5 v26 `ConditionalPredictor` interface
  (upstream's version no longer attaches to a CPU);
- `FilteredGshareBP`, a new gem5 predictor: gshare plus a bias filter, with an option to
  also keep filtered branches out of the global history;
- an RTL implementation of the same predictor, checked in simulation (Icarus) against the
  gem5 model; synthesis (Yosys, Cadence Genus) scripts included, not yet run;
- 9 RISC-V microbenchmarks (13 variants) with a predicted outcome for each, and the
  scripts, configs, raw data and plots for every experiment.

See `docs/PROPOSAL.md` for the plan, `docs/NOTES.md` for the lab log (setup problems,
validation, decisions), and `docs/AI_USE.md` for how AI tools were used.

## Layout
| Path | Contents |
|---|---|
| `configs/bp_se.py` | gem5 config: O3 core, 32 KiB L1I/L1D, 512 KiB L2, DDR4; `--bp` picks the predictor |
| `workloads/` | Benchmarks (`*.c`, `bench.h`) and `Makefile` (QEMU and gem5 builds, `make check`) |
| `gem5-patches/0001-gshare-port.patch` | gshare port (git format-patch) |
| `gem5-patches/0002-filtered-gshare.patch` | `FilteredGshareBP` (git format-patch, applies on top of 0001) |
| `gem5-patches/0002-filtered-gshare/` | `FilteredGshareBP` sources, `apply.py` (alternative to `git am`), standalone unit tests |
| `scripts/run_matrix.py` | Runs an experiment matrix in parallel (resumable) |
| `scripts/parse_stats.py` | One CSV per experiment: ROI metrics, checksum check, storage bits |
| `scripts/plot.py` | Figures in `results/plots/` and the summary tables |
| `rtl/` | SystemVerilog filtered gshare (and gshare baseline), testbench, Yosys and Cadence flows; see `rtl/README.md` |
| `results/<exp>.csv` | Parsed results; raw gem5 output goes in `results/raw/` (archived separately, see below) |

## Requirements
- gem5 `stable` (v26.0, commit 9d36889), built as `build/RISCV/gem5.opt`. Tested on
  Ubuntu 26.04 / WSL2, GCC 15.2, Python 3.14.
- Bootlin toolchain `riscv64-lp64d--glibc--stable-2026.08-1` (path set by `CROSS` in
  `workloads/Makefile`) and `qemu-riscv64` for `make check`.
- Python 3 with matplotlib for the plots.

## Reproducing
```sh
# 1. gem5 with both predictor patches (on a branch of gem5 stable)
cd ~/gem5 && git checkout -b bp-project 9d36889
git am <repo>/gem5-patches/0001-gshare-port.patch
git am <repo>/gem5-patches/0002-filtered-gshare.patch
scons build/RISCV/gem5.opt -j$(nproc)

# 2. workloads, and expected checksums from QEMU
make -C workloads all check

# 3. experiments (GEM5 defaults to ~/gem5/build/RISCV/gem5.opt)
scripts/run_matrix.py compare -j14    # existing predictors, default sizes
scripts/run_matrix.py filter  -j14    # main experiment: filtered gshare vs gshare
scripts/run_matrix.py hist    -j14    # gshare history-length sweep
scripts/run_matrix.py size    -j14    # table-size sweep
scripts/run_matrix.py penalty -j14    # front-end depth and ROB size
for e in compare filter hist size penalty; do scripts/parse_stats.py $e; done
scripts/plot.py
```
Each run's region of interest is the workload kernel only: workloads built with
`-DGEM5` call `m5 reset_stats` and `m5 dump_stats` around it, and the parser uses the
first stats dump. Every gem5 run's printed checksum is compared with the QEMU output
(`checksum` column); a mismatch is reported on stderr.

The unit tests for `FilteredGshareBP` need no gem5 build:
`sh gem5-patches/0002-filtered-gshare/test/run_tests.sh`.

## FilteredGshareBP in one paragraph
Each filter entry holds the branch's last outcome and a run-length counter
(`filter_conf_bits`, default 3). The counter counts repeats of the last outcome and resets
when the direction changes. Once it saturates (7 repeats), the filter predicts the branch
and the gshare table is **not** updated, unless the filter was wrong. With
`filtered_in_history=False`, filtered branches are also not shifted into the global
history. Storage = gshare counters x 2 + filter entries x (1 + conf bits) + history bits.
In the experiments, `fgshare` with N/2 counters and N/4 filter entries uses the same
storage as `gshare` with N counters. With `filter_size=0` it reduces exactly to the ported
gshare; the `filter` experiment checks this against the `compare` runs.

## Metrics
Conditional MPKI and accuracy use committed branch counts
(`branchPred.committed_0::DirectCond`, `mispredicted_0::DirectCond`).
`lookups_per_branch` (predictor lookups per committed branch) is a wrong-path proxy;
`squash_cycles` and the L1/L2 miss counts separate branch effects from memory effects.
`storage_bits` counts the conditional predictor only (BTB, RAS and indirect predictor are
the same in every configuration).

## Results
_TODO: headline figure and table from `scripts/plot.py` once `filter` and `hist` have run._

## Known issues and limitations
- gem5 v26 SE mode corrupts `argv` for static RISC-V glibc binaries (root cause not
  found). Workaround: arguments are compiled into each gem5 binary (`-DBENCH_ARGS`).
- Microbenchmarks, not SPEC: each isolates one branch behaviour, so results show
  mechanisms, not expected gains on real applications.
- Plain TAGE mispredicts the period-4 pattern (26 MPKI) but not periods 8-32; not explained
  (see `docs/NOTES.md`).
- `compare` uses each predictor's default size, so it is not storage-matched (gshare and
  bimodal ~0.5 KB, tournament ~7.3 KB, bi-mode ~6 KB); `size` and `filter` are.
- Raw gem5 output (~1 MB per run) is kept out of git; it is archived as
  `results/raw.tar.xz` _(TODO: attach to a GitHub release)_.
