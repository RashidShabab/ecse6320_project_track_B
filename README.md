# Filtering Biased Branches out of gshare

*A storage-matched study in gem5 (RISC-V), with RTL in the CVA6 core and an ASAP7 7 nm layout*

This project was completed for ECSE 6320: Advanced Computer Systems (Track B, Topic 4: gem5-based
branch prediction and speculation). It asks whether, **at a fixed predictor storage budget**, it pays
to spend part of the budget on a small per-PC *bias filter*, so that strongly biased branches stop
training (and aliasing in) the gshare pattern table. It uses gem5 v26 (RISC-V, O3 core, SE mode), a
gshare port and a new `FilteredGshareBP` predictor, 13 RISC-V microbenchmark variants with a predicted
outcome for each, and an RTL version of the predictor checked against the gem5 model. The RTL
predictor was then built into the frontend of the CVA6 RISC-V core and run on its cycle-accurate
Verilator model (120 runs), synthesized onto the ASAP7 7 nm standard cells, and placed and routed
to GDS with Cadence Genus/Innovus.
Full environment: `env/`.

![Routed ASAP7 layouts of gshare 1K and fgshare 1K](figures/asap7_layout_1024.png)

*Routed ASAP7 7 nm layouts at the same storage (2,058 bits): gshare with 1,024 counters and fgshare with
512 counters and a 256-entry filter, each about 45 × 45 µm (Cadence Innovus; report §13.4).*

## Report

- [Report.pdf](report/Report.pdf)
- [Report.tex](report/Report.tex) (LaTeX source)
- [Report.md](report/Report.md) (Markdown; `make report` rebuilds the other two)
- [Proposal](docs/PROPOSAL.md) and [lab notes](docs/NOTES.md) (setup problems, validation, every
  experiment's results and open questions)

## AI use

- [AI-use note](report/Report.md#19-ai-use-note) (report §19; summary in [docs/AI_USE.md](docs/AI_USE.md))

## How to reproduce

On Linux (tested on WSL2), from this folder:

```bash
# 1. gem5 v26 stable with both predictor patches, on a branch
cd ~/gem5 && git checkout -b bp-project 9d36889
git am <repo>/src/gem5/patches/0001-gshare-port.patch
git am <repo>/src/gem5/patches/0002-filtered-gshare.patch
scons build/RISCV/gem5.opt -j$(nproc)          # inside the venv that has scons
cd <repo>

# 2. workloads, expected checksums (QEMU), unit tests, environment snapshot
make && make check                              # -> src/workloads/build/, expected.txt
make test                                       # FilteredGshareBP unit tests, no gem5 build needed
make env                                        # -> env/system_info_<time>.txt

# 3. experiments (GEM5 defaults to ~/gem5/build/RISCV/gem5.opt; resumable)
for e in compare filter hist size penalty; do python3 scripts/run_matrix.py $e -j14; done
python3 scripts/run_matrix.py filter --dry-run  # list the runs without starting them

# 4. results and figures
make parse                                      # results/raw/<exp>/ -> results/processed/<exp>.csv
make plots                                      # -> figures/*.png (needs matplotlib)
make report                                     # -> report/Report.tex, Report.pdf (needs pandoc, pdflatex)

# 5. RTL: Icarus Verilog 12, Yosys >= 0.10
make rtl-sim rtl-synth

# 6. CVA6: CVA6 at ba7dec142 + src/cva6/patches/0001-fgshare-bp.patch,
#    Verilator model built with `make verilate defines=FGSHARE_BP`; see src/cva6/README.md
make -C src/cva6/sw                             # bare-metal workloads (riscv-none-elf-gcc)
python3 scripts/run_cva6.py -j10                # 120 runs, ~2.3 GB of memory each
python3 analysis/parse_cva6.py && python3 analysis/plot_cva6.py

# 7. ASAP7 synthesis: ASAP7_ROOT = asap7sc7p5t_28 with LIB/NLDM/*.lib unpacked
cd src/cva6/pd && ./yosys_asap7.sh && python3 yosys_summary.py
# 8. CVA6's BHT vs the predictor with its branch queue (needs sv2v and CVA6_BP)
./synth_cva6_bp.sh && python3 yosys_summary.py
```

The five sweeps are 908 gem5 runs, about 3 hours with 14 runs in parallel. Run long sweeps inside
`tmux`. Raw gem5 output (~1 MB per run, 785 MB in all) is in git only as
`results/raw_20261210.tar.xz`; `parse` and `plots` need it unpacked only to rebuild
`results/processed/`, which is committed.

## Headline results

| Question | Result | Setting |
|---|---|---|
| Does filtering help at equal storage? | **No.** Mean conditional MPKI fgshare / gshare: 24.78 / 22.07, 21.59 / 21.43, 25.51 / 20.90, 20.85 / 20.02; IPC 1–5 % lower | 4 budgets, 0.5–32 Kbit, 13 workloads |
| Biased branches also out of the history? | **No.** 23.84 / 25.81 / 25.73 / 21.71 MPKI; IPC up to 6 % lower | same |
| Where it does help | `interp` at 256 counters: 5.0 → 0.2 MPKI (aliasing relief, the intended effect); `correlated` at some budgets | — |
| Where it hurts | Long loops (`pattern16/32/64`) double their misses: a run of ≥ 7 taken looks biased, the filter misses the exit | every budget |
| gshare history length | `correlated` 87.0 MPKI at 2 bits (TAGE level) vs 99.4 at the default 11; `bfs` best at 14 bits (12.9) | 2,048 counters, H = 1–24 |
| Predictors vs. storage | Tournament best at every storage point (18.0–19.0 MPKI vs gshare 19.9–22.1); bimodal flat at 29.4 from 0.1 to 16 KB | 4 predictors × 5 sizes |
| Misprediction penalty | Each extra front-end stage costs **1.00 cycle per misprediction** (0.97–1.01 on every branch-bound workload); TAGE-SC-L's IPC lead over bimodal grows from 21 % to 43 % at +16 cycles | +0/4/8/16 cycles, ROB 64–512 |
| ROB size | No interaction with prediction: TAGE-SC-L / bimodal IPC ratio 1.21 at every ROB size; 128 entries already enough | — |
| RTL | 48 / 48 vector runs match the gem5 C++ model (44 / 44 with wrong-path injection); 10 / 10 injected bugs caught; at equal storage within ~1 % of gshare in cells and LUTs, but 8–14 logic levels deeper on xc7 | Icarus 12, Yosys 0.71 |
| Inside CVA6 | **Same result as gem5.** Mean MPKI fgshare 26.1 / 22.5 / 28.4 vs gshare 21.7 / 21.6 / 21.4; IPC 1.5–2.9 % lower; stock BHT 31.5. gem5 and CVA6 agree at r = 0.986 (log MPKI); 0 desyncs, all checksums ok | CVA6 RTL (Verilator), 256 / 1K / 4K counters, 12 workloads |
| Two predict ports | Chaining slot 1's history through slot 0 nearly doubles the logic depth (19 → 37); assuming slot 0 not taken restores 22 with identical predictions | Yosys, equivalence test |
| ASAP7 7 nm | Filter: −0.3 to +4.8 % area, worst path within 6 % of gshare (1.70 / 1.43 / 1.19 vs 1.71 / 1.35 / 1.16 GHz, no wires); nh 29–33 % slower; flip-flops = storage bits | Yosys + ABC, RVT TT, `sta.py` |
| ASAP7 place and route | All register paths meet 2 GHz; the same-cycle predict path sets the clock (gshare 1.68 / 1.35 / 1.00 GHz, fgshare 1.89 / 1.42 / 1.05); fgshare −11 % to +3 % of gshare in area, power and predict delay; nh 47 % slower at 1K; 1.7 / 7.1 / 27 mW (gshare, vectorless) | Genus + Innovus 25.13, extracted wires |
| vs CVA6's BHT | With the branch queue CVA6 needs, gshare 256 is 5.2× the BHT's area (2,284 vs 438 µm², 85 % queue) for −31 % MPKI and +3.8 % IPC; worst path is the queue's training path | `synth_cva6_bp.sh` (sv2v + Yosys) |

Main findings: on these kernels the filter loses to simply spending the same bits on a larger
gshare table, and both lose to a tournament predictor. The microbenchmarks have few static
branches, so there is almost no capacity aliasing for the filter to relieve (bimodal does not
change from 0.1 to 16 KB); the one aliasing case (`interp` at 256 counters) is fixed by the filter
as intended. History length moves MPKI more than filtering does, and a deeper front end makes
every extra misprediction cost more, so the filter's losses grow on deeper pipelines. Inside the CVA6 core
the filter loses for the same reasons, and in 7 nm cells it is nearly free in area and clock speed,
while keeping filtered branches out of the history costs about 30 % in clock speed.

## Test system

| Item | Value |
|---|---|
| Host | Intel Core Ultra 7 265H, 16 cores, 32 GB RAM; Ubuntu 26.04.1 on WSL2 (kernel 6.6) |
| Simulator | gem5 v26.0 stable (commit 9d36889) + 2 patches, branch `bp-project`, `build/RISCV/gem5.opt` |
| Simulated core | RISC-V O3, 3 GHz, ROB 192 (default), SE mode, 1 core |
| Simulated memory | 32 KiB L1I, 32 KiB L1D, 512 KiB private L2, dual-channel DDR4-2400, 2 GiB |
| Workload toolchain | Bootlin `riscv64-lp64d--glibc--stable-2026.08-1` (GCC 15.3), `-O2 -march=rv64gc -static`; QEMU 10.2.1 for checksums |
| Host tools | GCC 15.2, Python 3.14, matplotlib 3.10, SCons 4.11, Icarus Verilog 12.0, Verilator 5.032, Yosys 0.71 (YoWASP) |
| CVA6 | CVA6 `cv64a6_imafdc_sv39` at commit ba7dec142 + `src/cva6/patches/0001-fgshare-bp.patch`, Verilator 5.008, `riscv-none-elf-gcc` 13.1 with newlib |
| Cell library | ASAP7 `asap7sc7p5t_28`, RVT, typical corner (NLDM); 4×-scaled LEF and Quantus files for Innovus |
| Physical design | Cadence Genus 25.13 and Innovus 25.13 (ECSE server) |

## Repository layout

| Path | Contents |
|---|---|
| `Makefile` | Workloads, `check`, `test`, `env`, `parse`, `plots`, `rtl-sim`, `rtl-synth` |
| `src/workloads/` | 7 C kernels + `bench.h` (ROI markers, checksum), 13 variants built by `src/workloads/Makefile` |
| `src/gem5/bp_se.py` | gem5 config: O3 core, caches, DDR4; `--bp` picks the predictor, `--entries`, `--hist`, filter, ROB and front-end-depth knobs |
| `src/gem5/patches/0001-gshare-port.patch` | gshare ported to the gem5 v26 `ConditionalPredictor` interface |
| `src/gem5/patches/0002-filtered-gshare.patch` | `FilteredGshareBP` (applies on top of 0001) |
| `src/gem5/patches/0002-filtered-gshare/` | Its sources, `apply.py` (alternative to `git am`), standalone unit tests |
| `src/rtl/` | SystemVerilog filtered gshare (and gshare baseline), testbench, Yosys and Cadence flows; see `src/rtl/README.md` |
| `src/cva6/` | Two-port predictor for CVA6, CVA6 glue and patch, checks, bare-metal workloads, ASAP7 flows (`pd/`); see `src/cva6/README.md` |
| `scripts/run_cva6.py` | Runs the CVA6 matrix on the Verilator model; skips finished runs |
| `scripts/run_matrix.py` | Runs an experiment matrix in parallel; skips finished runs |
| `scripts/env_capture.sh` | Host, gem5 commit, toolchain and tool versions |
| `scripts/build_report.py` | `report/Report.md` → `Report.tex` and `Report.pdf` (figures copied to `report/report_figures/`) |
| `results/raw_20261210.tar.xz` | All raw output, compressed (12 MB): gem5 `stats.txt`, `config.ini`, `simout.txt`, `simerr.txt` per run, and the console output of every CVA6 run |
| `results/raw_pd_20261210.tar.xz` | Genus and Innovus reports and logs of the 9 ASAP7 configurations (1.7 MB; host and user names redacted) |
| `results/processed/<exp>.csv` | One row per run: ROI metrics, checksum check, storage bits; `rtl_synth.csv`, `cva6.csv`, `asap7_yosys.csv`, `asap7_cva6_bp.csv`, `asap7_innovus.csv` |
| `results/logs/` | Sweep logs (`ok` / `FAIL` per run) |
| `analysis/` | Parser and plotting scripts (below) |
| `figures/` | All plots |
| `env/` | System snapshots |
| `report/` | Report (Markdown, LaTeX, PDF) |
| `docs/` | Proposal, lab notes, AI-use note |

## Experiments

Every run's region of interest is the workload kernel only (`m5 reset_stats` / `dump_stats`), and
every gem5 run's printed checksum is compared with QEMU (`checksum` column). All 908 runs: `ok`.

| Experiment | Runs | What it measures | Hypothesis | Outcome |
|---|---|---|---|---|
| `compare` | 117 | 9 gem5 predictors at default sizes × 13 workloads | Bimodal fails `correlated`; all fail `random`; pattern-period limit where the history length says | Supported: bimodal / global-history ratio on `correlated` 1.50 (theory 1.5); `random` flat at ~77; period limits as predicted, except plain TAGE at P = 4 (open) |
| `filter` | 260 | gshare vs fgshare vs fgshare-nh at 4 equal budgets; filter size and confidence bits at 1,024 counters | Filtering wins at small tables with biased + correlated mixes, fades at large tables | Not supported: worse on average at every budget; wins only on `interp` (256) and `correlated` (some budgets) |
| `hist` | 63 | gshare MPKI vs history length 1–24 bits, 2,048 counters | Long history dilutes short correlations | Supported: `correlated` best at 2 bits (87.0), worse than bimodal at 24 |
| `size` | 260 | 4 predictors × 256–64 K entries (0.1–272 KB) | Diminishing returns as the table grows | Supported, but returns vanish almost at once (few static branches); tournament best at every storage |
| `penalty` | 208 | bimodal vs TAGE-SC-L: +0/4/8/16 front-end cycles; ROB 64/128/256/512 | Mispredictions cost more on deeper pipelines and larger windows | Depth: supported, 1.00 cycle per misprediction per stage. ROB: not supported, no interaction with prediction |
| `cva6` | 120 | CVA6 BHT and gshare / fgshare / nh at 256, 1K, 4K counters × 12 workloads, on the CVA6 RTL | The gem5 ranking holds in a real in-order core | Supported: same ranking and mechanisms, r = 0.986 with gem5; 5–6 cycles per misprediction |
| ASAP7 | 9 | The two-port predictor block, same 9 predictor configurations | At equal storage the filter costs little area but lengthens the predict path | Area supported (−0.3 to +4.8 %); clock not hurt for fgshare; nh 29–33 % slower. After place and route: same for fgshare, nh slower only at 1K (+47 %) |
| ASAP7 vs BHT | 10 | CVA6's BHT, and the 9 configurations with CVA6's branch queue | (added after the main results) | The queue, not the tables, dominates the cost at small sizes: 5.2–18× the BHT's area |

## Workloads

| Variant | Kernel | Branch behaviour | Role |
|---|---|---|---|
| `sorted`, `random`, `biased` | `data_branch.c` | One data-dependent branch on sorted / random / 90 %-biased data | Near-oracle; nothing helps; filter target |
| `correlated` | `correlated.c` | Two random branches and their XOR | Global history must beat bimodal |
| `pattern4`–`pattern64` | `pattern.c` | Loop exit with period P | Each predictor's effective history length |
| `interp` | `interp.c` | Switch-based bytecode interpreter | Indirect jumps + mixed conditionals |
| `sort` | `sort.c` | Merge / insertion sort, random data | Hard data-dependent comparisons |
| `bfs` | `bfs.c` | Graph search on a random graph | Irregular branches mixed with cache misses |
| `ptrchase` | `ptrchase.c` | Linked-list walk larger than L2 | Control: memory-bound, predictable branches |

Arguments are compiled into each gem5 binary (`-DBENCH_ARGS`), because gem5 v26 SE mode corrupts
`argv` for static RISC-V glibc binaries. The CVA6 matrix uses the 12 variants without `ptrchase`, and
its `sorted` build prepares the input with a counting sort instead of `qsort` (same array; `qsort`
alone took hours on the RTL model).

## FilteredGshareBP

Each filter entry holds the branch's last outcome and a run-length counter (`filter_conf_bits`,
default 3). The counter counts repeats of the last outcome and resets when the direction changes.
Once it saturates (7 repeats), the filter predicts the branch and the gshare table is **not**
updated, unless the filter was wrong. With `filtered_in_history=False` (`fgshare-nh`), filtered
branches are also not shifted into the global history. Storage = gshare counters × 2 + filter
entries × (1 + conf bits) + history bits. `fgshare` with N/2 counters and N/4 filter entries uses
the same storage as `gshare` with N counters. With `filter_size=0` it reduces exactly to the
ported gshare; the `filter` experiment checks this against `compare` (identical on all 13
workloads).

## Metrics

| Column | Meaning |
|---|---|
| `cond_mpki`, `cond_accuracy` | Committed conditional branches (`branchPred.committed_0::DirectCond`, `mispredicted_0::DirectCond`) |
| `ipc`, `cycles`, `insts` | Region of interest only |
| `storage_bits` | Conditional predictor only (BTB, RAS and indirect predictor are the same everywhere), from `config.ini` |
| `lookups_per_branch` | Predictor lookups per committed branch: a wrong-path proxy |
| `l1d_miss`, `l1i_miss`, `l2_miss` | Separate branch effects from memory effects |
| `filtered_frac`, `filter_mispred`, `gshare_mispred`, `gshare_updates` | FilteredGshareBP internals |

## Analysis scripts and figures

| Script | Figures | Shows |
|---|---|---|
| `parse_stats.py` | — | `results/raw/<exp>/` → `results/processed/<exp>.csv`; checksum check |
| `plotstyle.py` | — | Shared colours (one per predictor in every figure), loading, layout helpers |
| `plot_compare.py` | `compare_cond_mpki.png` | MPKI heatmap, 9 predictors × 13 workloads |
| `plot_filter.py` | `filter_summary.png` | Mean MPKI and geomean IPC vs storage, gshare vs both filtered variants |
| | `filter_delta.png` | Per-workload MPKI change vs gshare at equal storage (diverging heatmap) |
| | `filter_mpki.png`, `filter_ipc.png` | Per-workload MPKI and IPC vs storage |
| | `filter_sensitivity.png` | Confidence bits and filter size at the 1,024-counter budget |
| `plot_hist.py` | `hist_mpki.png` | gshare MPKI vs history length |
| `plot_size.py` | `size_summary.png`, `size_mpki.png` | Predictors vs storage: mean and per workload |
| `plot_penalty.py` | `penalty_depth.png`, `penalty_rob.png` | IPC vs extra front-end cycles and ROB size |
| `plot_diagram.py` | `fgshare_datapath.png` | FilteredGshareBP datapath (report Figure 2) |
| `parse_cva6.py` | — | CVA6 console output → `results/processed/cva6.csv`; checksum and desync check |
| `plot_cva6.py` | `cva6_summary.png`, `cva6_delta.png`, `cva6_vs_gem5.png` | CVA6 MPKI and IPC vs storage, per-workload change, CVA6 vs gem5 |
| `plot_timeline.py` | `experiment_timeline.png` / `.drawio` | Every experiment in the order it was run |
| `plot_organization.py` | `report_organization.png` | Organization of the report (report Figure 1) |
| `pd_summary.py` | `asap7_innovus.csv`, `asap7_layout_1024.png` | ASAP7 place-and-route table and layout figure, rebuilt from `results/raw_pd_20261210.tar.xz` and the server's layout images (no Cadence tools needed) |
| — | `filtered_gshare_module.drawio` | Editable block diagram of the RTL module and its pins |

Each plot script also prints the numbers behind its figure. Run them from `analysis/` or with `make plots`.

## Design notes and pitfalls caught

- **gem5 v26's gshare could not be used.** `GshareBP` still derived from `BPredUnit` and could not
  be attached as `conditionalBranchPred`; patch 0001 ports it, validated against theory
  (11-bit history: pattern P = 4 perfect, one miss per period from P = 8).
- **Two workloads did not test what they claimed.** `random` repeated the same array, so large
  predictors memorized it (TAGE-SC-L 53 MPKI on a coin flip); gcc deleted the XOR branch in
  `correlated` by jump threading. Both were found because results disagreed with the predicted
  outcome, and fixed (one pass over 256 K elements; branch hidden behind an empty `asm`).
- **Predictor size units differ in gem5.** `LocalBP` sizes are in bits, tournament and bi-mode in
  counters; `bp_se.py` converts so `--entries` always counts 2-bit counters.
- **Deep front ends panic gem5's O3 model.** `TimeBuffer out-of-bounds access` at tick 0 for
  +8 / +16 cycles: the O3 time buffers default to 5 entries. `bp_se.py` sizes them to the delay
  (buffer capacity only, no timing change; ≤ 4 extra cycles keep the default).
- **Filtered gshare regression check.** `filter_size=0` must equal the ported gshare: unit test
  against a separate re-implementation, and in gem5 against the `compare` runs.
- **RTL vectors come from the gem5 C++ model itself**, not a second re-implementation, and the
  testbench injects wrong-path predictions before each repair.

## Limitations

- **Microbenchmarks, not SPEC.** Each isolates one branch behaviour, and together they have few
  static branches, so there is little capacity aliasing; results show mechanisms, not expected gains on
  real applications.
- **Open anomalies:** plain TAGE mispredicts the period-4 pattern (26 MPKI) but not periods 8–32
  (TAGE-SC-L gets it right); `correlated` is erratic across `filter` budgets; `fgshare-nh` doubles
  `pattern8`. See `docs/NOTES.md`.
- **`compare` is not storage-matched** (each predictor at its gem5 default size, 4–512 Kbit);
  `size` and `filter` are.
- **`squash_cycles` is 0 in every run**: the parser reads a stat name that gem5 v26 no longer
  emits. Not used in any result above.
- **SE mode, one core, no OS effects**; region of interest is the kernel only.
- **ASAP7 layouts are not tape-out ready.** All 9 configurations were placed and routed with Cadence
  Genus/Innovus (`src/cva6/pd/run_pd.sh`, results in `results/processed/asap7_innovus.csv`), but the
  layouts have via-enclosure DRC violations, follow-pin power rails only, and vectorless power.
- **CVA6:** bare-metal kernels on one in-order configuration; the predictor replaces only the BHT's
  direction prediction.
- **Raw output is in git only compressed:** `results/raw_20261210.tar.xz` (12 MB; all gem5 runs, 785 MB unpacked, and
  the console output of every CVA6 run). Unpack with `tar -xJf results/raw_20261210.tar.xz -C results`.
