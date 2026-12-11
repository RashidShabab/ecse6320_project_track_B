# Filtered gshare inside CVA6

The filtered gshare (`FilteredGshareBP` in gem5, `src/rtl/` as a standalone module) placed in a
real RISC-V core: the frontend of [CVA6](https://github.com/openhwgroup/cva6) (6-stage, in-order,
RV64GC), simulated cycle by cycle with Verilator and running the same 13 workloads bare-metal.
Matrix: CVA6's own BHT, plus gshare / fgshare / fgshare-nh at the 256, 1K and 4K-counter
budgets of the gem5 `filter` experiment, on 12 of the 13 workloads (120 runs). `ptrchase`
(memory-bound, almost no mispredictions) and the 16K budget were dropped to save simulation
time; the runs of them that finished are kept in `results/raw/cva6_dropped/`.
It answers two questions the gem5 study could not:

1. Does the result (filtering loses at equal storage) hold in a different, real pipeline?
2. What does it cost to build: how does the predictor fit a frontend that fetches two
   compressed instructions per cycle and has no place to keep predictor state per branch?

## Files

| Path | Contents |
|---|---|
| `rtl/fgshare_core.sv` | The predictor: same algorithm as `src/rtl/src/filtered_gshare.sv`, with NPRED predictions per cycle and runtime sizing (`cfg_*` inputs under `MAX_*` maxima) |
| `rtl/fgshare_bp.sv` | CVA6 glue: in-flight branch queue, history repair, plusarg configuration, perf events |
| `rtl/run_core_check.sh` | `fgshare_core` vs the gem5 C++ model's golden vectors, through `src/rtl/tb/` |
| `rtl/tb/filtered_gshare_compat.sv` | Wraps `fgshare_core` in the old module's interface for that testbench |
| `rtl/tb/tb_port_equiv.sv` | Two-port equivalence test (see "Second prediction port") |
| `rtl/synth/fgshare_fixed.sv` | Yosys top: one fixed configuration |
| `patches/0001-fgshare-bp.patch` | Everything changed in CVA6; applies to upstream `ba7dec142` |
| `sw/` | Bare-metal workload builds: riscv-tests `crt.S`/`test.ld`, `common/cva6_rt.c` (HTIF syscalls for newlib, ROI counters) |

Runner: `scripts/run_cva6.py`; parser: `analysis/parse_cva6.py`; plots: `analysis/plot_cva6.py`.

## How the predictor sits in CVA6

```
 fetch (frontend.sv)                                    execute (branch_unit)
 ┌───────────────────────────────────────────┐          ┌──────────────────────┐
 │ instr_realign → slots 0,1 (PC, is_branch) │          │ resolved_branch      │
 │        │                                  │          │ {pc, taken,          │
 │        ▼                                  │          │  mispredict}         │
 │  fgshare_core ──► taken[0..1] ──► next PC │          └─────────┬────────────┘
 │   (GHR, tables)       │                   │                    │ in order,
 │        ▲              ▼ consumed by       │                    │ 1 per cycle
 │        │      instr queue: push {pc,meta} │                    ▼
 │        │      ┌───────────────────────┐   │   head = resolved branch?
 │        └──────┤ in-flight branch queue├───┼──► yes: train from meta; on mispredict
 │   fix / set   └───────────────────────┘   │        GHR = shift(meta.ghr, outcome)
 └───────────────────────────────────────────┘    no : count a desync (should be 0)
   flush (mispredict, exception, fence, CSR): clear queue, GHR = last resolved history
```

- **Why a queue.** CVA6's own predictors (`bht.sv`, `bht2lvl.sv`) are indexed by PC alone and
  trained with the resolved branch's PC. A global-history predictor must train the entry it
  read at fetch, which depends on the history *then*, and CVA6 does not carry predictor state
  down the pipeline. The queue holds `{pc, meta}` for every conditional branch the instruction
  queue accepts (BOOM calls this structure the fetch target queue). CVA6 resolves branches in
  program order, one per cycle, and the controller flushes the frontend in the same cycle as
  every mispredict, so the resolved branch is always the queue head. The PC compare checks it:
  every run reports `desync` events, and all runs so far report 0.
- **Training at resolve, not commit**, as CVA6's own BHT does (gem5 trains at commit).
- **History** holds conditional branches only; gem5's gshare also shifts in unconditional
  jumps. Bare-metal binaries come from GCC 13 + newlib instead of GCC 15 + glibc, so PCs and
  code differ too. CVA6 and gem5 numbers are therefore compared as trends, not digit for digit.
- **`sorted` setup.** The CVA6 build of `sorted` sorts its input with a counting sort
  (`-DSETUP_COUNTING_SORT`, set for that variant only in `sw/Makefile`) instead of `qsort`.
  It produces the same array, and the checksum still matches QEMU. `qsort` needed roughly
  100–200 M instructions before the region of interest, which took hours per run on the RTL
  model. The kernel is unchanged; its instruction count moved by one (1,703,650 →
  1,703,651) because `main` compiles slightly differently. The predictor and caches enter
  the kernel warmed by a different setup, which cannot matter for `sorted` (every predictor
  is at about 0 MPKI). The `random` and `biased` binaries are unaffected: their loaded
  images are byte-identical to the ones used before the change.
- **Selection at run time.** With `+define+FGSHARE_BP` the frontend has both CVA6's stock
  BHT and fgshare; `+bp_mode=0` uses the BHT (the stock core, bit for bit), `+bp_mode=1` uses
  fgshare with `+bp_glog`, `+bp_hist`, `+bp_fen`, `+bp_flog`, `+bp_conf`, `+bp_inhist`.
  Table entries beyond the configured size are never indexed, so one model covers the sweep.
- **Perf counters.** New `mhpmevent` codes: `0x17` conditional branches resolved, `0x18`
  conditional mispredicts, `0x19` filtered branches, `0x1A` filter mispredicts, `0x1B` desyncs.
  `sw/common/cva6_rt.c` programs them in `roi_begin()` and prints them in `roi_end()`.
- **Testbench.** `+rvfi_trace=0` stops the RVFI tracer from writing every instruction to a
  file (163 MB per 2 M cycles; it dominated run time).

## Second prediction port

CVA6 (RV64GC) fetches 32 bits per cycle, so two compressed branches can share a fetch block
and both need a prediction. Slot 1 should see the history after slot 0. The first version
chained it through slot 0's prediction (read → predict → shift → fold → read), and Yosys
(generic gates, 1,024-counter budget) showed what that costs:

| Configuration | cells | flip-flops | logic depth |
|---|---|---|---|
| gshare, 1 port | 7,434 | 2,058 | 19 |
| gshare, 2 ports, chained | 8,876 | 2,058 | 37 |
| fgshare, 1 port | 7,832 | 2,058 | 20 |
| fgshare, 2 ports, chained | 9,965 | 2,058 | 38 |

Slot 1 is only used when slot 0 is predicted not taken (a taken branch ends the fetch block),
so its history can simply assume a 0 was shifted in; only the history *register* needs slot
0's real prediction. `tb/tb_port_equiv.sv` checks the two versions against each other with
random traffic (200 K cycles per history mode, ~106 K cycles with slot 1 in use; every used
output and the history register equal; an injected bug gives 20,751 mismatches). The first 12
runs used the chained version; the model was then rebuilt with the final one, and the
equivalence test shows the two give identical predictions.

After the change (same flow and budget):

| Configuration | cells | flip-flops | logic depth |
|---|---|---|---|
| gshare, 2 ports | 8,983 | 2,058 | 22 (was 37) |
| fgshare, 2 ports | 10,272 | 2,058 | 22 (was 38) |
| fgshare-nh, 2 ports | 10,147 | 2,058 | 39 |

The second port now costs 3 levels and ~1,500 cells (~20 %) over a single port. It does not
help fgshare-nh: there, whether slot 0 enters the history depends on slot 0's filter lookup,
so slot 1's table read still waits on slot 0's read. Keeping biased branches out of the
history is therefore not only less accurate (gem5) but also harder to build in a
two-wide fetch.

## Reproduce

```bash
# CVA6 at upstream ba7dec142 with its submodules and Verilator/Spike set up as CVA6 documents
cd <cva6> && git apply <repo>/src/cva6/patches/0001-fgshare-bp.patch
make verilate defines=FGSHARE_BP -j$(nproc)     # -> work-ver/Variane_testharness (~1 min)
cd <repo>
export CROSS=<toolchain>/bin/riscv-none-elf-     # bare-metal GCC + newlib (GCC 13.1 used here)
make -C src/cva6/sw                             # -> src/cva6/sw/build/*.elf
CVA6_BP=<cva6> python3 scripts/run_cva6.py -j10 # 120 runs, resumable, ~2.3 GB each
python3 analysis/parse_cva6.py && cd analysis && python3 plot_cva6.py
src/cva6/rtl/run_core_check.sh                  # 88 checks vs gem5 vectors (Icarus)
```

On this machine CVA6 also needed its link order changed for the locally built Spike
(`-L$(SPIKE_INSTALL_DIR)/lib` before `-L$(RISCV)/lib`, plus `-ldisasm` and `fesvr_dpi.cc`);
that is environment setup, not part of the patch. The runner preloads a 7-line helper
(`tools/noatexit.c`, built on first use) that skips C++ static destructors, which avoids a
double free in CVA6's `libfesvr` when the simulator exits.

## Results

All 120 runs completed with the QEMU checksum and 0 desyncs (`results/processed/cva6.csv`,
log `results/logs/cva6_run.log`). Conditional MPKI:

| Workload | BHT | g256 | fg256 | nh256 | g1K | fg1K | nh1K | g4K | fg4K | nh4K |
|---|---|---|---|---|---|---|---|---|---|---|
| sorted | 0.03 | 0.03 | 0.01 | 0.01 | 0.05 | 0.01 | 0.01 | 0.06 | 0.01 | 0.01 |
| random | 76.88 | 77.13 | 76.53 | 76.80 | 77.21 | 76.84 | 76.86 | 77.21 | 76.96 | 77.08 |
| biased | 16.01 | 16.06 | 15.98 | 17.74 | 16.02 | 15.95 | 16.67 | 16.05 | 16.01 | 16.81 |
| correlated | 130.61 | 90.68 | 130.78 | 97.75 | 90.25 | 88.54 | 130.58 | 87.56 | 130.70 | 130.28 |
| pattern4 | 55.57 | 0.07 | 0.03 | 0.05 | 0.01 | 0.02 | 0.06 | 0.02 | 0.05 | 0.02 |
| pattern8 | 27.81 | 13.93 | 13.93 | 27.86 | 13.93 | 13.93 | 27.83 | 13.92 | 35.54 | 41.55 |
| pattern16 | 13.90 | 6.95 | 13.90 | 13.94 | 6.96 | 13.92 | 13.92 | 6.95 | 18.23 | 13.90 |
| pattern32 | 6.95 | 3.49 | 6.96 | 7.01 | 3.50 | 6.96 | 6.97 | 3.50 | 8.45 | 6.95 |
| pattern64 | 3.48 | 1.75 | 3.49 | 3.48 | 1.75 | 3.49 | 3.48 | 1.75 | 4.95 | 3.48 |
| interp | 0.36 | 0.19 | 0.21 | 0.28 | 0.18 | 0.21 | 0.17 | 0.16 | 0.20 | 0.17 |
| sort | 27.40 | 29.37 | 29.25 | 33.17 | 28.46 | 28.19 | 31.99 | 27.53 | 27.42 | 31.45 |
| bfs | 19.43 | 20.90 | 22.29 | 28.70 | 20.70 | 21.73 | 20.23 | 22.43 | 22.09 | 19.94 |
| **mean** | **31.54** | **21.71** | **26.11** | **25.57** | **21.58** | **22.48** | **27.40** | **21.43** | **28.39** | **28.47** |

- **Same conclusion as gem5:** at equal storage the filter doesn't beat gshare. Mean MPKI is
  21.4–21.7 for gshare against 22.5–28.4 for fgshare, and geomean IPC is 0.5–2.9 % lower.
  Every history predictor beats the stock BHT (31.5 MPKI).
- **Where it loses:**
  - Loop exits in `pattern16`–`pattern64` repeat for longer than the 3-bit confidence
    (7), so the filter claims them and mispredicts every exit (MPKI doubles).
  - On `correlated`, fgshare lands at either gshare's level or the BHT's (~130)
    depending on table size, as in gem5's `filter` experiment.
- **Agreement with gem5:** Pearson r = 0.986 on log MPKI over 108 matching points. The
  biggest gaps are fgshare at 4K on the pattern loops (worse on CVA6) and gem5's gshare-256
  on `interp` (5.04, an outlier on the gem5 side). Neither was investigated.
- **Penalty:** about 5–6 cycles per conditional misprediction (cycles vs mispredictions
  across the 10 predictors of each workload).

Figures: `figures/cva6_summary.png`, `figures/cva6_delta.png`, `figures/cva6_vs_gem5.png`
(`python3 analysis/plot_cva6.py`, which also prints these tables).
Standard-cell synthesis of the predictor block on ASAP7 (area, timing): see `pd/README.md`.
