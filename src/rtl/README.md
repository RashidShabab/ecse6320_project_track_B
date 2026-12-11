# RTL: filtered gshare predictor

**Status:** complete. All gem5 runs and all RTL simulations (standalone and in CVA6) are done;
the results are in report §9–§13.

A synthesizable SystemVerilog version of `FilteredGshareBP`
(`src/gem5/patches/0002-filtered-gshare`). The same module with `FILTER_ENTRIES = 0` is a
plain gshare, so baseline and proposal come from one RTL source and are compared at equal
storage. Verified against golden vectors made by the C++ predictor that runs inside gem5;
synthesized with Yosys (generic gates and Xilinx 7-series). Scripts for Cadence Genus and
Xcelium are included but were not run. The two-port version used in CVA6, and its ASAP7
standard-cell results, are in `src/cva6/`.

## Files
| Path | Contents |
|---|---|
| `src/filtered_gshare.sv` | The predictor |
| `tb/gen_vectors.cc` | Golden vectors from the gem5 C++ model (built against the unit-test stubs) |
| `tb/tb_filtered_gshare.sv` | Self-checking testbench: replays vectors, injects wrong-path predictions |
| `tb/rtl_transcript.py` | Bit-level Python transcription of the RTL equations (algorithm check without an HDL simulator) |
| `configs.txt` | Configurations shared by simulation and synthesis |
| `run_sim.sh` | Vectors + Icarus simulation of every configuration -> `build/sim_results.txt` |
| `synth/run_synth.sh`, `synth/summarize.py` | Yosys flows -> `build/synth_summary.csv` |
| `cadence/genus.tcl`, `cadence/constraints.sdc` | Genus logic synthesis (set `LIB_DIR` / `LIB_FILES` to a cell library) |
| `cadence/xcelium.sh` | Same testbench in Xcelium |

## Interface and timing
| Port | Dir | Meaning |
|---|---|---|
| `pred_valid`, `pred_pc`, `pred_uncond` | in | Predict a branch this cycle (fetch) |
| `pred_taken`, `pred_meta` | out | Same-cycle prediction and the branch's metadata |
| `fix_valid`, `fix_meta`, `fix_taken` | in | A mispredicted branch resolved: rebuild the history |
| `upd_valid`, `upd_meta`, `upd_taken` | in | A branch commits: train the tables |

- **Predict** is a combinational table read (single-cycle predictor). At the clock edge the
  speculative global history (GHR) shifts in the predicted direction (taken for an
  unconditional branch), unless the branch was filtered and `FILTERED_IN_HIST = 0`.
- **Fix** sets GHR = `shift(meta.ghr, real outcome)`, or `meta.ghr` for a filtered branch kept
  out of the history. It has priority over a same-cycle predict, which is on the wrong path.
  This is gem5's `update(squashed = true)`.
- **Update** writes the tables, so only committed branches train (gem5's `update(squashed =
  false)`). gshare is written if the branch was not filtered or the filter was wrong; the
  filter entry counts repeats of its last outcome and restarts on a direction change.
- `pred_meta` = {uncond, filtered, prediction, filter index, gshare index, GHR before the
  branch}: `HIST_BITS + log2(G) + log2(F) + 3` bits. It is the RTL form of gem5's
  `BPHistory` and must travel with the branch to fix and commit.

```
            pred_pc ─┬───────────────────────────────┐
                     │  [PC_SHIFT +: log2 G]         │ [PC_SHIFT +: log2 F]
       ┌─────┐  fold │                               ▼
       │ GHR ├──►XOR─┴► gidx ─► gshare table      filter table ─► conf == max ? ─► filtered
       └──▲──┘           (G × 2-bit counters)     (F × {dir, conf})
          │                     │ MSB                  │ dir                 │
          │                     └──────────►  MUX  ◄───┘◄────────────────────┘
          │                                    │
          │ shift / restore (fix)              ▼
          └──────────────────────────────  pred_taken, pred_meta
 commit: upd_meta ─► gidx/fidx ─► saturating +1/−1 (if !filtered || wrong); filter run-length
```

Storage = `G·CTR_BITS + F·(1 + CONF_BITS) + HIST_BITS` bits. Budget-matched pairs in
`configs.txt`: `g256` vs `fg128`, `g1024` vs `fg512`, `g4096` vs `fg2048`.

`RESET_TABLES = 1` clears the tables on reset (flip-flop arrays: simulation, ASIC).
`RESET_TABLES = 0` clears them with an `initial` block and has a single clocked write per
table, so FPGA tools can map them to LUTRAM (used by the `xc7` Yosys flow).

## Running
```sh
cd rtl
./run_sim.sh                 # all configs; or ./run_sim.sh fg512 g1024
synth/run_synth.sh           # all configs, both Yosys flows
CFG=fg512 G=512 F=256 H=10 C=3 INH=1 PERIOD=0.5 genus -f cadence/genus.tcl
```
Requires `iverilog` >= 11 and `yosys` >= 0.10 (`sudo apt install iverilog yosys`).

## Verification
1. The C++ model is the gem5 predictor itself, already checked against a separate gshare
   re-implementation and for squash correctness (`src/gem5/patches/0002-filtered-gshare/test`).
2. `gen_vectors` runs it in order on 4 traces (`mix`: biased branches + XOR-correlated
   triple + loop + jump; `loop`: period-8 loop exit; `alias`: 600 branches with mixed biases;
   `rand`) and records every committed branch's prediction.
3. The testbench drives the RTL with the same branches and requires the same prediction
   for every one, and the same misprediction count. After each misprediction it issues 0-1
   random wrong-path predictions (raise `WRONG_PATH` for more) before the fix, so a match
   also shows that fix restores the history and that the wrong path never trains the tables.
4. Configurations cover plain gshare, filter on/off-history, 2-bit confidence, history
   longer than the index (XOR folding), a no-reset RAM-style variant, and a 2-entry edge case.

**Status (2026-12-06):**
- **Icarus 12.0 (`./run_sim.sh`): 48 / 48 runs pass** (11 configurations + the RAM-style
  `fg512`, × 4 traces, 20,000 branches each). Every committed prediction and every
  misprediction count equals the C++ model's. Also 44 / 44 with `WRONG_PATH=5`
  (up to 5 wrong-path predictions per misprediction, 25,004 on `edge2`/`rand`).
- **Mutation check:** 10 injected RTL bugs (fix without history restore, fix with the wrong
  outcome, gshare trained on filtered branches, gshare not trained on filter misses, no
  run-length reset, confidence threshold off by one, filtered branches entering the history
  in `nh` (predict and fix separately), no XOR folding, counters wrapping) are all detected,
  each on at least 3 of the 4 traces.
- **Verilator 5.032 lint:** clean at the default level except `WIDTHTRUNC` on `FMASK`
  (intended: `FE - 1` always fits in `FIDX_BITS`). `-Wall` adds only unused PC bits and the
  dropped MSB of `shift_in`'s temporary.
- `tb/rtl_transcript.py` (bit-level Python transcription) also matches the C++ vectors on all
  11 configurations × 4 traces.
- Yosys 0.71 (YoWASP build), `synth/run_synth.sh`, all configurations, both flows (summary
  copied to `results/rtl_synth.csv`). Generic: flip-flops = storage bits everywhere. xc7: the
  tables map to LUTRAM (e.g. `fg128`: 2 RAM128X1D + 4 RAM64X1D, 25 LUTs, 8 FFs).

  | config | bits | generic cells | generic depth | xc7 LUT | xc7 LUTRAM | xc7 depth |
  |---|---|---|---|---|---|---|
  | g256 | 520 | 3,468 | 17 | 24 | 4 | 28 |
  | fg128 | 520 | 3,449 | 18 | 25 | 6 | 36 |
  | g1024 | 2,058 | 13,982 | 20 | 47 | 16 | 32 |
  | fg512 | 2,058 | 13,831 | 21 | 45 | 16 | 46 |
  | g4096 | 8,204 | 53,977 | 24 | 128 | 64 | 47 |
  | fg2048 | 8,204 | 53,563 | 22 | 123 | 64 | 61 |

  At equal storage the filter costs no extra logic (within ~1 %), but lengthens the xc7
  predict path by 8-14 levels. Depth is a Yosys cell count, not timing; timing in ASAP7 cells
  for the two-port version is in `src/cva6/pd/README.md`.
- Scope: the testbench keeps one branch in flight (in-order, like the C++ vectors), so
  overlapping predict/update traffic to the same entry is not exercised.

## Limitations
- The single-cycle combinational read suits small tables. A larger predictor would use SRAM
  with a registered read, and so a two-stage predict with a history-update bypass. Not
  modelled.
- The update port reads the counter it writes (read-modify-write) through a second read
  port; the testbench never issues an update and a predict to the same entry in one cycle.
- Yosys reports cell counts and logic depth (`ltp`) here, not timing. For timing in a real
  cell library see the ASAP7 results of the two-port version in `src/cva6/pd/`.
