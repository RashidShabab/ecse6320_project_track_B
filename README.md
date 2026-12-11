# Filtering Biased Branches out of the gshare Predictor

*A storage-matched study in gem5 (RISC-V), with RTL in the CVA6 core and an ASAP7 7 nm layout*

ECSE 6320 (Track B) project: at a fixed storage budget, does a small bias filter make gshare more accurate?\
Tested in gem5 (RISC-V), in the CVA6 core's RTL, and on ASAP7 7 nm cells through to a routed layout.

![Routed ASAP7 layouts of gshare 1K and fgshare 1K](figures/asap7_layout_1024.png)

*Routed ASAP7 7 nm layouts at the same storage (2,058 bits): gshare with 1,024 counters and fgshare with
512 counters and a 256-entry filter, each about 45 × 45 µm (Cadence Innovus; report §13.5).*

## Report

| Project | Topic | Platform | Report |
|---|---|---|---|
| Track B | Filtering biased branches out of the gshare predictor (Topic 4: branch prediction) | gem5 v26 (RISC-V O3), CVA6 RTL (Verilator), ASAP7 7 nm (Genus/Innovus) | [PDF](report/Report.pdf) |

## AI use

- [AI-use note](report/Report.md#19-ai-use-note) (report §19)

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
tar -xJf results/raw_20261210.tar.xz -C results  # raw gem5 output, needed only to re-parse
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
# 9. Place and route (Cadence Genus + Innovus, ASAP7 4x LEF/QRC; see src/cva6/pd/README.md)
./run_pd.sh                                     # 9 configurations -> build/<cfg>/pnr/*.gds, pd_summary.csv
cd ../../..
# 10. Without Cadence: rebuild the place-and-route table and layout figure from the archive
python3 analysis/pd_summary.py                  # -> results/processed/asap7_innovus.csv, figures/asap7_layout_1024.png
```

The five sweeps are 908 gem5 runs, about 3 hours with 14 runs in parallel. Run long sweeps inside
`tmux`. Raw gem5 output (~1 MB per run, 785 MB in all) is in git only as
`results/raw_20261210.tar.xz`; `parse` and `plots` need it unpacked only to rebuild
`results/processed/`, which is committed. The Genus/Innovus reports and logs are in
`results/raw_pd_20261210.tar.xz`; step 10 needs only Python and Pillow.

## Experiment timeline

![Experiments in chronological order](figures/experiment_timeline.png)

*Every experiment in the order it was run (report Figure 15). Solid boxes completed; dashed boxes were superseded
or stopped. Arrows mark a result that led to the next run.*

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
| `scripts/run_matrix.py` | Runs an experiment matrix in parallel; skips runs that exited normally with the QEMU checksum |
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
| `docs/` | Proposal, lab notes |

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
