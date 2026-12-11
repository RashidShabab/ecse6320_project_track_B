# Lab notes

Running log of setup problems, validation findings, and decisions. These feed the
report's methodology, limitations, and AI-use sections.

## 2026-11-19

### Environment
- gem5 `stable` branch (v26.0), commit 9d36889, built as `build/RISCV/gem5.opt`
  (GCC 15.2, Python 3.14, Ubuntu 26.04 on WSL2, 16 cores). Capstone not found, so
  disassembly in traces uses gem5's own decoder.
- Workloads: Bootlin `riscv64-lp64d--glibc--stable-2026.08-1`, `-O2 -march=rv64gc -static`.

### gem5 v26 SE mode corrupts argv (RISC-V, static glibc)
- Symptom: every workload printed `checksum=0` under gem5; `strtol(argv[1])` returned 0.
- `--debug-flags=Stack` shows `argsInit` writing the argument strings to the correct
  addresses (e.g. `"1234"` at `0x7fffffffffffffe6`), but the program reads random
  bytes there. It happens with gem5's own `configs/deprecated/example/se.py`
  too, so it is not caused by our config. QEMU user mode is fine.
- Root cause not isolated (time-boxed). Something overwrites the top of the initial
  stack page between load and `main`.
- **Workaround:** gem5 builds take their arguments from a compile-time string
  (`-DBENCH_ARGS`), one binary per variant (`src/workloads/Makefile`).
- **Safeguard:** `make check` records each variant's QEMU output, and
  `analysis/parse_stats.py` marks every gem5 run whose checksum differs. Any other
  memory corruption would show up the same way.

### First m5op macro was wrong
- The first `roi_begin()/roi_end()` set `a0/a1` in one asm statement and issued the
  m5op in another. gem5 writes the op's result into `a0`, and gcc kept a live value in
  `a0` between the two statements. Fixed by emitting argument setup and the op as one
  asm statement that declares `a0/a1` clobbered.

### `pattern` workload redesigned
- Version 1 used a *random* pattern of period P. Tournament got period 32 and 64
  more accurate than period 16, which contradicts "needs P bits of history". The
  reason is that a random pattern's position is identified by any ~log2(P)+few
  history bits, so it doesn't need P bits.
- Version 2 uses the loop-exit shape: P−1 taken, then 1 not taken. This really
  needs P−1 history bits. With tournament (11-bit local history):
  P = 4, 8 are perfect; P = 16, 32, 64 miss exactly one branch per period:
  accuracy 97.92 / 98.96 / 99.48 %, matching 1 − 1/(3P) exactly. Each period has
  3P conditional branches (pattern branch, wrap-around branch, loop branch), and the
  wrap-around branch is predicted correctly from global history once the pattern
  branch resolves.

### Smoke test (tournament, default sizes) matches theory
| workload | cond. accuracy | expectation |
|---|---|---|
| sorted | 100.0 % | trivial |
| random | 74.8 % | data branch ~50 %, loop branch ~100 % → ~75 % |
| biased | 94.6 % | 90 % data branch + loop branch → ~95 % |
| correlated | 69.1 % (401,553 misses) | 2 random branches × 200 K misses = 400 K; XOR branch learned |
| ptrchase | 100 %, IPC 0.01, 400 K L2 misses | memory-bound control case |

### Stats used
- Committed counts: `branchPred.committed_0::DirectCond` and
  `branchPred.mispredicted_0::DirectCond`. `branchPred.condPredicted` also counts
  wrong-path lookups, so it's used only as a wrong-path proxy
  (`lookups_per_branch`).
- The first stats dump is the region of interest (reset at kernel start, dump at end).

### Upstream gem5 issue found
- `GshareBP` (src/cpu/pred/gshare.{hh,cc}) still derives from `BPredUnit`, not
  `ConditionalPredictor`, and implements the old interface. It compiles, but it
  can't be used as `conditionalBranchPred`. Porting it is step 1 of our modification.

### First `compare` run (8 predictors × 13 workloads): two workload flaws found
- **`random` was memorizable.** Version 1 made 20 passes over the same 32 K-element
  array. Big predictors learned the repeated sequence: TAGE-SC-L 64KB got 53 MPKI and
  L-TAGE 61, against ~78 for bimodal, on a branch that should be a coin flip. Version
  2 makes one pass over 256 K elements (fits in L2). `biased` had the same flaw.
- **`correlated` had no correlated branch.** All predictors, bimodal included,
  scored ~111 MPKI. gcc threaded the jumps: inside each path it already knew b1 and
  b2, so it deleted the `b1 ^ b2` branch. Version 2 hides `b3` behind an empty asm
  with a `"+r"` operand. The disassembly now shows three separate `beqz` branches.
- Both flaws only surfaced because the results disagreed with theory. That's why
  every workload has a predicted outcome before it's run.

### History-length validation (pattern sweep) matches theory
Each iteration of the `pattern` kernel has 3 conditional branches, so a period-P
loop-exit pattern needs ~3P bits of **global** history, or ~P bits of **local**
history.

| predictor | history | P that should fail | observed failures (MPKI > 0) |
|---|---|---|---|
| bimodal | none | all | 4, 8, 16, 32, 64 |
| tournament | 11-bit local | P > ~11 | 16, 32, 64 |
| bi-mode | ~13-bit global | 3P > 13 → P ≥ 8 | 8, 16, 32, 64 |
| TAGE | 130-bit global max | 3P > 130 → P = 64 | 64 (plus 4, see below) |
| L-TAGE, TAGE-SC-L | TAGE + loop predictor | none | none |

- **Open anomaly:** plain TAGE fails P = 4 (26 MPKI, exactly half of bimodal's) but
  handles P = 8–32. MPP-8KB also does worse at P = 4 than P = 8. Not yet explained.
  Possibilities are TAGE's minimum history (5) interacting with the 12-branch
  period, or speculative-history handling in a very tight loop. Investigate later or
  report as open.

### Branch effects isolated from memory effects
- L2 misses are essentially the same for every predictor (ptrchase 400,000 on all 8;
  bfs 25,554–25,556; sort within 1.2 %, the spread coming from wrong-path loads).
- Indirect mispredictions are identical across predictors (same indirect predictor),
  so IPC differences come from the conditional predictor.

### Fixed workloads re-validated (conditional MPKI, all checksums ok)
| workload | bimodal | tournament | bi-mode | TAGE | TAGE-SC-L 64KB | MPP-8KB |
|---|---|---|---|---|---|---|
| random | 76.9 | 77.2 | 77.4 | 77.3 | 76.9 | 76.9 |
| correlated | 130.6 | 88.9 | 92.6 | 87.2 | 87.0 | 106.7 |
| biased | 16.0 | 16.1 | 16.1 | 15.0 | 14.6 | 14.8 |
- `random` is now flat across predictors (±0.5 MPKI): the "nothing helps" case.
- `correlated`: theory says bimodal misses 600 K (two random branches + the XOR
  branch), global-history predictors 400 K. Ratio 1.5; measured 130.6 / 87.0 = 1.50.
  MPP-8KB learns the XOR branch only partly (106.7).

### Size units differ between gem5 predictors
- `LocalBP.localPredictorSize` is in **bits** (`localPredictorSets = size / localCtrBits`).
  `TournamentBP` and `BiModeBP` sizes are in **counters**. The first compare run therefore
  gave bimodal 1,024 counters (2 Kbit), not 2,048. `bp_se.py` now converts, so `--entries`
  always counts 2-bit counters, and the bimodal compare runs were redone.

### gshare port validated (2,048 counters, 11-bit history)
- Patch: `src/gem5/patches/0001-gshare-port.patch` (gem5 branch `bp-project`).
- Behaves as an 11-bit global-history predictor should: random 77.4 (no help),
  pattern P=4 perfect (3P = 12 ≈ 11 bits), P ≥ 8 one miss per period, sorted ≈ 0.
- **correlated: 99.4 MPKI**, only partway between bimodal (130.6) and TAGE (87.2).
  The XOR branch depends only on the last 2 outcomes, but gshare indexes with all
  11 history bits. The other 9 bits hold random outcomes from earlier iterations,
  so each (branch, outcome) pair is spread over up to 2^9 table entries that each
  train rarely and alias with other branches. That is *history dilution*. TAGE
  avoids it by also having short-history tables. Expected fix: a shorter history
  (`--hist`); to be checked in the history sweep.
- **bfs: gshare 21.5 MPKI, worse than bimodal (19.4).** Mostly-biased branches pay
  the dilution and aliasing cost without gaining from history. This motivates the
  planned bias filter.
- Bimodal re-run with the corrected size (2,048 counters): results are unchanged to
  within 0.01 MPKI. These kernels have few static branches, so there is no aliasing
  at either size.

## 2026-12-06

### FilteredGshareBP (src/gem5/patches/0002-filtered-gshare)
- Design: per-PC filter entry = last outcome + 3-bit run-length counter (resets on a
  direction change). Saturated (7 repeats) -> the filter predicts, and gshare is trained
  only if the filter was wrong. Option `filtered_in_history=False` also keeps filtered
  branches out of the global history.
- Storage matching: fgshare with N/2 counters + N/4 filter entries x 4 bits = 2N bits =
  gshare with N counters. Default history = log2(N), the matched gshare's history.
- New SimObject in its own files (not a GshareBP subclass), so the ported gshare stays
  untouched; added to the gem5 tree by `apply.py`.
- Unit tests against stub gem5 headers (`test/run_tests.sh`, ASan + UBSan):
  - filter_size = 0 reproduces a separate re-implementation of the ported gshare exactly
    (2 sizes x 3 history lengths x 3 traces);
  - injected wrong-path branches + squashes leave committed misses unchanged;
  - synthetic trace (40 branches 99 % biased + the XOR triple), misses gshare vs fgshare:
    256 counters 88.7 K vs 38.2 K, 1 K 58.4 K vs 33.8 K, 4 K 32.4 K vs 30.7 K. The gain
    shrinks as the table grows, as predicted;
  - keeping biased branches out of history: loop-exit P = 8 drops from 12.5 K misses to
    32 (the history now spans the whole period), but the biased mix gets much worse
    (82.5 K at 256). Interpretation: a biased branch that just flipped is unfiltered for
    its next ~8 executions, and its gshare index then comes from a history made mostly of
    random outcomes. To confirm in gem5.

### Storage of the `compare` configurations
`parse_stats.py` now reports `storage_bits` from config.ini. Default sizes are far from
matched: bimodal 4 Kbit, gshare 4.1 Kbit, bi-mode 49 Kbit, tournament 59 Kbit, MPP 66 Kbit,
TAGE-SC-L 64/512 Kbit (TAGE and L-TAGE have no stated budget in gem5). So `compare`
shows mechanisms, not cost-efficiency; the `size` and `filter` sweeps are storage-matched.

### RTL (src/rtl/)
- `filtered_gshare.sv`: one module for both predictors (FILTER_ENTRIES = 0 is gshare).
  Single-cycle combinational predict; fix (misprediction repair) and update (commit) ports;
  `pred_meta` plays the role of gem5's BPHistory.
- Golden vectors come from the gem5 C++ model itself (`tb/gen_vectors.cc`), not from a second
  re-implementation. The testbench adds random wrong-path predictions before each repair.
- No HDL simulator was available when it was written, so the RTL equations were transcribed
  bit for bit into Python (`tb/rtl_transcript.py`): it matches the C++ vectors on all 11
  configurations x 4 traces, with up to 5 wrong-path predictions per misprediction.
  Icarus 12.0 (`run_sim.sh`), 2026-12-06: 48 / 48 runs pass (12 configs x 4 traces), and
  44 / 44 with up to 5 wrong-path predictions per misprediction. 10 injected RTL bugs are all
  caught. Verilator lint clean apart from an intended width truncation (`FMASK`).
  Yosys 0.71 (YoWASP, pip, no sudo), all 10 configs x 2 flows (`synth/run_synth.sh`,
  copy of the summary in `results/rtl_synth.csv`). Generic flow: FFs = storage bits in every
  config. At equal storage fgshare is within ~1 % of gshare in cells and LUTs (halving the
  gshare table pays for the filter), but its xc7 logic depth is 8-14 levels longer (filter
  saturation check + mux in front of the output). Standard-cell results: `src/cva6/pd/` (ASAP7).
- Side observation from the vectors: the period-8 loop with its back-edge jump needs 16
  history bits; fg512 with H = 10 misses every exit, with H = 16 almost none (21 / 8000).

### `filter` experiment (gem5, 260 runs, all checksums ok)
Storage-matched pairs: gshare N counters vs fgshare N/2 counters + N/4 filter entries
(520 / 2,058 / 8,204 / 32,782 bits, identical in each pair per `storage_bits`).
- Regression check: fgshare e2048, filter 0, H = 11 equals the `compare` gshare run exactly
  (cond mispredictions and cycles) on all 13 workloads.
- **Headline: no win at equal storage.** Mean cond MPKI over the 13 workloads, and geomean
  IPC relative to gshare:

  | budget (gshare ctrs) | gshare | fgshare | fgshare-nh | IPC fg/g | IPC nh/g |
  |---|---|---|---|---|---|
  | 256 | 22.07 | 24.78 | 23.84 | 0.983 | 0.985 |
  | 1,024 | 21.43 | 21.59 | 25.81 | 0.988 | 0.946 |
  | 4,096 | 20.90 | 25.51 | 25.73 | 0.947 | 0.942 |
  | 16,384 | 20.02 | 20.85 | 21.71 | 0.974 | 0.981 |
- Wins: interp at 256 (5.0 -> 0.2: aliasing relief, the intended effect); correlated at
  1,024 (100.6 -> 90.1) and 16,384 (93.8 -> 88.6); bfs with nh at 1,024 / 4,096
  (21.6 -> 19.4, 20.7 -> 19.2).
- **Loops with long trip counts double their misses** (pattern16/32/64, every budget): a run
  of >= 7 taken looks biased, the filter takes the branch, misses the exit, and gshare misses
  again while the filter relearns. Longer runs fix it (conf 4 restores pattern16, conf 5
  pattern32) but cost storage.
- Confidence sweep at the 1,024 budget (mean MPKI): c1 24.55, c2 23.46, c3 21.59, c4 21.13,
  c5 20.95 vs gshare 21.43, but c4 / c5 use 2,314 / 2,570 bits vs 2,058: not a matched win.
- Filter size does not matter here: 32-256 entries all give 21.59 (few static branches in
  these kernels; a limitation of microbenchmarks).
- **Open:**
  - correlated is erratic across budgets: fgshare 131 / 90 / 131 / 89, nh the opposite pattern.
    131 = bimodal level, so the XOR branch is not learned at all in those configs. Guess:
    history folding into the half-size table (H = log2 N, index log2 N - 1) interacting with
    the branch PCs. Not verified.
  - nh doubles pattern8 (12.8 -> 25.6), opposite to the unit-test loop trace (12.5 K -> 32).
    Possibly related to the RTL-vector observation above (period-8 loop + back-edge jump needs
    16 history bits).
  - biased at 16,384: fgshare 20.8 vs 16.1; bfs at 16,384: nh 19.0 vs 10.5.

### `hist` experiment (gshare, 2,048 counters, 63 runs, all checksums ok)
H = 11 equals the `compare` gshare run exactly on all 7 workloads. Conditional MPKI
(figure: `figures/hist_mpki.png`):

| workload | 1 | 2 | 4 | 6 | 8 | 11 | 14 | 18 | 24 |
|---|---|---|---|---|---|---|---|---|---|
| correlated | 130.6 | **87.0** | 113.1 | 114.3 | 103.1 | 99.4 | 100.3 | 101.1 | 135.0 |
| bfs | 19.4 | 19.4 | 27.8 | 21.3 | 21.8 | 21.5 | **12.9** | 13.9 | 18.1 |
| sort | 38.6 | **38.4** | 39.6 | 41.6 | 40.3 | 39.1 | 39.8 | 59.8 | 66.1 |
| interp | 0.3 | 0.3 | 0.3 | 5.0 | 5.0 | 0.2 | 0.2 | 0.2 | **0.1** |
| biased | **16.0** | 16.0 | 26.2 | 17.1 | 16.1 | 16.0 | 16.1 | 16.5 | 26.0 |
| pattern8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 |
| pattern16 | 6.3 | 6.3 | 6.3 | 6.3 | 6.3 | 6.3 | 6.3 | 6.3 | 6.3 |

- **History dilution confirmed** (see "gshare port validated"): correlated at H = 2 is 87.0,
  the TAGE value (87.2) and exactly the 2-bit correlation the XOR branch needs. H = 1 is
  bimodal (130.6); every bit past 2 makes it worse; H = 24 is worse than bimodal.
- bfs wants a long history: H = 14 gives 12.9 vs 21.5 at the default 11 (TAGE: 8.9).
  sort degrades past H = 14.
- gshare never learns pattern8 / pattern16 at any H up to 24: each loop iteration contains
  other branches too, so one period spans more history than gshare can use once a long
  history is XOR-folded into the 11-bit index. TAGE gets both to 0.
- Isolated spikes at single lengths (biased H = 4: 26.2; bfs H = 4: 27.8; interp H = 6-8: 5.0)
  with normal neighbours look like index collisions for particular (PC, history)
  combinations. The erratic correlated results in `filter` may be the same effect rather
  than a filter mechanism. Not verified.
- Consequence for `filter`: history length moves MPKI more than filtering does, and every
  `filter` config used H = log2(gshare budget) (8-14), far from the best H for correlated (2)
  and bfs (14).

### `size` experiment (4 predictors × 5 sizes, 260 runs, all checksums ok)
`entries` = 256, 1024, 4096, 16384, 65536 means something different per predictor, so the
comparison is by `storage_bits`. Mean conditional MPKI over the 13 workloads:

| storage | bimodal | gshare | bi-mode | tournament |
|---|---|---|---|---|
| ~0.1-0.3 KB | 29.42 | 22.07 / 21.43 | - | - |
| ~1 KB | 29.42 | 20.90 | 20.42 (0.8 KB) | **19.01** (0.8 KB) |
| ~3-4 KB | 29.42 | 20.02 | 20.47 (3 KB) | **18.82** (3.5 KB) |
| ~12-16 KB | 29.42 | 19.85 | 19.90 (12 KB) | **18.53** (15 KB) |
| 48-272 KB | - | - | 19.76-19.84 | **18.02** (272 KB) |

- Size barely matters: the microbenchmarks have few static branches, so there is almost no
  capacity aliasing. Bimodal is flat from 0.1 to 16 KB; the others gain 1-2 MPKI over a
  64-256x storage range. Most of the mean is irreducible here (random ~77, correlated
  ~88-130, sort ~38, biased 16).
- gshare 256-16384 reproduces the `filter` gshare baseline exactly (22.07 / 21.43 / 20.90 /
  20.02).
- Tournament is best at every storage point (1.3-1.9 MPKI below gshare), from its local
  history: pattern8 0.0 vs 12.8 for gshare and bi-mode at every size; pattern16 0.0 only at
  the largest size.
- The only clear capacity effect is bfs: gshare 20.7 -> 10.5 between 1 and 4 KB
  (tournament and bi-mode at ~12 KB), then slightly worse again at the largest sizes
  (larger tables warm up more slowly in a short ROI? not verified).
- gshare at 256 entries: interp 5.0 vs 0.2 (aliasing), which alone pulls its mean IPC to
  2.30 (2.39 at larger sizes). Otherwise IPC is flat with size (bi-mode 2.398 throughout).
- Consequence for `filter`: storage-matched filtered gshare at 4 KB (20.85) loses both to
  the same bits as a bigger gshare (20.02) and to tournament (18.82). With so little
  capacity pressure these workloads cannot show the aliasing relief a bias filter is meant
  to give; a limitation for the report.

### `penalty` sweep: O3 time-buffer panic at deep front ends
All 52 runs with `--extra-frontend-delay` 8 or 16 panicked at tick 0: "TimeBuffer
out-of-bounds access! Wire index -17 is outside valid range [-5, +5]". O3 `forwardComSize`
/ `backComSize` default to 5, shorter than decodeToRenameDelay (9, 17). `src/gem5/bp_se.py`
now sets both to max(5, decodeToRenameDelay); this only sizes the buffers, and delays
<= 4 keep the default, so the 0/4 and ROB runs are unaffected. Failed runs rerun.

### Status, 2026-12-11
All experiments are finished: gem5, standalone RTL, CVA6, and ASAP7 synthesis and place and
route. These two documents (proposal, notes) are final; the AI-use note is report §19.
