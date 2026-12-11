<style>
@media print {
  h1, h2, h3 { break-after: avoid; page-break-after: avoid; }
  h2 + p, h3 + p { break-after: avoid; page-break-after: avoid; }
  p:has(+ table) { break-after: avoid; page-break-after: avoid; }
  table { break-inside: avoid; page-break-inside: avoid; }
  thead { display: table-header-group; }
  tr { break-inside: avoid; page-break-inside: avoid; }
  img, .figure-caption { break-inside: avoid; }
  p:has(> img) { break-after: avoid; }
}
.cover-page { text-align: center; padding-top: 1.2in; min-height: 8in; break-after: page; page-break-after: always; }
.figure-caption { text-align: center; font-style: italic; }
</style>

<div class="cover-page" align="center">

<h2>ECSE 6320</h2>
<p>Advanced Computer Systems · Track B</p>
<br><br>
<h1>Filtering Biased Branches out of the gshare Predictor</h1>
<p>A storage-matched study in gem5 (RISC-V), with RTL in the CVA6 core and an ASAP7 7 nm layout</p>
<br><br>
<p>Submitted by Rashid Shabab</p>

</div>

## Table of contents

1. [Introduction](#1-introduction)
2. [Grading rubric coverage](#2-grading-rubric-coverage)
3. [Related work and the gap](#3-related-work-and-the-gap)
4. [Problem definition and design](#4-problem-definition-and-design)
5. [Methodology](#5-methodology)
6. [Validation and comparison of existing predictors](#6-validation-and-comparison-of-existing-predictors)
7. [Table size: diminishing returns](#7-table-size-diminishing-returns)
8. [Misprediction penalty: pipeline depth and window size](#8-misprediction-penalty-pipeline-depth-and-window-size)
9. [Filtered gshare vs. gshare at equal storage](#9-filtered-gshare-vs-gshare-at-equal-storage)
10. [History length](#10-history-length)
11. [Are the changes caused by branches?](#11-are-the-changes-caused-by-branches)
12. [RTL implementation](#12-rtl-implementation)
13. [Filtered gshare in the CVA6 core](#13-filtered-gshare-in-the-cva6-core)
14. [Anomalies and open questions](#14-anomalies-and-open-questions)
15. [Limitations](#15-limitations)
16. [Next steps](#16-next-steps)
17. [Reproducibility](#17-reproducibility)
18. [Conclusion and lessons learned](#18-conclusion-and-lessons-learned)
19. [AI-use note](#19-ai-use-note)
20. [References](#20-references)

## 1. Introduction

A pipelined processor fetches instructions long before it knows where a branch goes, so it guesses. A wrong guess
discards everything fetched after the branch. On the out-of-order core simulated here that costs about 9 cycles per
misprediction, and every extra front-end stage adds one more (§8, §11). The direction predictor, which guesses taken or
not taken for each conditional branch, is a small table that must answer in the fetch cycle. Its size is limited by
area and by how far its signals can travel in one cycle, not by what would be ideal. The question for a designer is
therefore never only "which predictor is most accurate" but "which is most accurate **for a given number of bits**".

gshare [3] is the classic answer for a small budget. It keeps one table of 2-bit counters and indexes it with the
branch address XORed with the recent global history, so one counter can learn how a branch behaves after a
particular pattern of earlier branches. The table is shared, though: every conditional branch trains it. That
includes the many branches that go the same way almost every time, such as loop back-edges and error checks. These
easy branches need no history at all, yet they occupy counters and alias with the hard, history-dependent branches
that do. The damage should grow as the table shrinks.

Chang, Evers and Patt [8] proposed the obvious fix in 1996: detect strongly biased branches and stop them from
updating the shared table. Later work moved biased branches out of the history as well [10]. But these schemes were
judged against predictors of their time and on benchmarks with thousands of static branches, and the filter's own
storage was rarely charged against it. This project asks a narrower question: **with the total predictor storage
held fixed, does it pay to spend part of it on a small per-branch bias filter, so that strongly biased branches stop
training the gshare table?** If a plain gshare twice the size does as well, the filter is not worth its bits.

To answer it, I:

- **ported gem5's gshare** to the gem5 v26 predictor interface (the upstream version can no longer be attached to a
  CPU), and added a new predictor, `FilteredGshareBP`, with an option to keep filtered branches out of the history
  (*nh*);
- **compared the two at four equal storage budgets** (520 bits to 32 Kbit) on 13 RISC-V microbenchmark variants, each
  with a predicted outcome written down before it ran;
- **set the result in context:** validated the setup against theory, compared nine existing gem5 predictors, and
  swept table size, history length, pipeline depth and ROB size;
- **built the predictor in SystemVerilog**, checked it against the gem5 model, and **integrated it into the frontend
  of CVA6** [17], an open-source RV64GC core, where it ran the same workloads on the cycle-accurate RTL model;
- **measured its hardware cost** on ASAP7 7 nm cells [18], first with Yosys and then through Cadence Genus and
  Innovus to a routed layout, and against CVA6's own branch predictor.

These were the main findings:

- **The filter does not pay for itself on these workloads.** At every budget the storage-matched filtered gshare has
  more mispredictions than a plain gshare of the same size, on the mean over the workloads (some workloads improve). The one case it was designed for, two branches aliasing in
  a tiny table (`interp` at 256 counters), it fixes completely.
- **Filtering a branch throws away its correlation.** In the loop workloads, all extra misses are made by the filter
  itself: it takes over the loop-exit branch and the wrap-around branch, both 15/16 biased, and mispredicts each once
  per period. gshare had predicted the wrap-around branch perfectly from the global history. A run-length filter
  cannot tell "biased" from "biased and correlated".
- **Capacity aliasing hardly exists in microbenchmarks.** Bimodal MPKI does not change at all between 0.1 and 16 KB,
  and the other predictors gain 1–2 MPKI over a 64–256× storage range. With little aliasing to remove, halving the
  gshare table to pay for the filter costs more than the filter gains.
- **History length matters more than filtering.** gshare's best history for `correlated` is 2 bits (87.0 MPKI,
  matching TAGE-SC-L 64 KB) against 99.4 at the default 11 bits.
- **Every misprediction costs about one extra cycle per added front-end stage** (0.97–1.01 on every branch-bound
  workload). A deeper pipeline makes the filter's extra misses more expensive, not less.
- **The result carries over to real hardware.** Inside the CVA6 core the filter loses for the same two reasons; the
  two models agree closely (r = 0.986), with two exceptions noted in §14. A second prediction port nearly doubled the
  logic depth until its history was decoupled, a cost gem5 cannot show.
- **The filter is cheap in hardware; the branch queue is not.** After place and route on ASAP7, fgshare is level with
  gshare in area, power and predict delay. Against CVA6's own 384-bit BHT, the cheapest history predictor is 5.2× the
  area, mostly for the branch queue that training at resolve needs.

**How this report is organized.** Figure 1 shows the organization of the report. §3 reviews related work and the gap this project addresses, and §4 defines the
question and the predictor. §5 describes the simulated system, the workloads and the correctness checks. §6–§8
validate the setup and measure table size and misprediction cost with existing predictors. §9 is the main
experiment, filtered gshare against gshare at equal storage, and §10–§11 test history length and whether the changes
come from branches. §12–§13 take the predictor to RTL, into the CVA6 core and onto ASAP7 cells. §14–§16 cover
anomalies, limitations and next steps, and §17–§19 reproducibility, conclusions and the AI-use note.

![Organization of the report](../figures/report_organization.png)

<p class="figure-caption">Figure 1. Organization of the report.</p>

## 2. Grading rubric coverage

+----------------------------------------+----------------------+------------------------------------------------+
| Category (points)                      | Where                | Evidence                                       |
+========================================+======================+================================================+
| **Literature and gap** (20)            | §3                   | - Two-level, hybrid and interference work      |
|                                        |                      | - Original update filter [8]                   |
|                                        |                      | - Bias-free history [10], TAGE-SC-L            |
|                                        |                      | - Gap: no storage-matched re-test              |
|                                        |                      | - Gap: no working gshare in gem5 v26           |
+----------------------------------------+----------------------+------------------------------------------------+
| **Problem and design** (40)            | §4, §5               | - One question, clear scope                    |
|                                        |                      | - Storage matched to the bit                   |
|                                        |                      | - Four baselines plus TAGE-SC-L                |
|                                        |                      | - Filter and nh designs                        |
|                                        |                      | - Hypotheses before the runs                   |
+----------------------------------------+----------------------+------------------------------------------------+
| **Implementation rigor** (45)          | §5, §6, §12, §13     | - gshare port checked against theory           |
|                                        |                      | - `filter_size=0` equals gshare                |
|                                        |                      | - QEMU checksums: 908 gem5 + 120 CVA6 runs     |
|                                        |                      | - RTL matches gem5 (48/48)                     |
|                                        |                      | - 10/10 injected bugs caught                   |
|                                        |                      | - Runs in CVA6, 0 desyncs                      |
|                                        |                      | - ASAP7 layouts of all 9 configurations        |
+----------------------------------------+----------------------+------------------------------------------------+
| **Analysis and insight** (45)          | §6–§11               | - MPKI, IPC, storage bits                      |
|                                        |                      | - Seven parameter sweeps                       |
|                                        |                      | - A mechanism for each main loss               |
|                                        |                      | - Losses traced to branches, not memory        |
+----------------------------------------+----------------------+------------------------------------------------+
| **Reproducibility and AI use** (20)    | §17, §19             | - One `make` target per step                   |
|                                        |                      | - Per-run CSVs and raw output in the repo      |
|                                        |                      | - Environment snapshot                         |
|                                        |                      | - AI-use note with AI errors found             |
+----------------------------------------+----------------------+------------------------------------------------+
| **Presentation** (30)                  | All, §14–§16, §18    | - 15 figures                                   |
|                                        |                      | - Hypothesis and outcome per experiment        |
|                                        |                      | - Anomalies and limitations                    |
|                                        |                      | - Next steps and lessons                       |
+----------------------------------------+----------------------+------------------------------------------------+

## 3. Related work and the gap

**Two-level and hybrid prediction.** Smith's 2-bit counters [1] predict each branch from its own past. Yeh and Patt's
two-level adaptive predictors [2] index a pattern history table (PHT) with recent outcomes. McFarling's gshare [3]
XORs the global history with the branch address so one table serves many (branch, history) pairs, and his
tournament predictor combines a local and a global component with a chooser.

**Interference.** Sharing one table means unrelated branches alias. Most of the later work attacks this. Branch
classification [4] assigns branch classes to the predictor that suits them. The agree predictor [5] stores whether a
branch agrees with its bias, so two aliased biased branches no longer fight. Bi-mode [6] splits the PHT into a
taken-biased and a not-taken-biased half with a bimodal chooser. The skewed predictor [7] uses several differently
hashed banks and a majority vote.

**Filtering the update.** The closest prior work is Chang, Evers and Patt [8]. They detect easily predictable branches
dynamically and stop them from updating the PHT, and report removing up to 30 % of mispredictions on `gcc` from
SPEC 95. My `FilteredGshareBP` is the same idea: a per-branch run-length detector that, once confident, predicts the
branch itself and stops it from training gshare. Two later papers go further in the same direction. Loh and Jiménez's
bias-based filtering [9] uses a perceptron's bias weight to skip updates for strongly biased branches, mainly to save
power. The bias-free predictor of Gope and Lipasti [10] keeps biased branches out of the global history altogether,
so a fixed history length reaches further back; my `filtered_in_history=False` option is a small-scale version of
that idea.

**State of the art.** TAGE [11] uses several tagged tables indexed with geometrically growing history lengths;
TAGE-SC-L [12] adds a statistical corrector and a loop predictor and won the 2016 branch-prediction championship. The
multiperspective perceptron [13] combines many feature tables. Current research still finds that the remaining
mispredictions come from a few hard branches and from capacity on server workloads with very large branch footprints
[14], and still uses update suppression as a tool [15].

**The gap.** Update filtering was proposed when the baseline was a small gshare or two-level predictor evaluated
with mispredictions alone, and its benefit was measured on benchmarks with thousands of static branches. Two
questions are open for a student-scale study. First, at a **strictly equal storage budget**, counting the filter's own
bits against it, does filtering beat simply spending those bits on a bigger table? Second, which branch behaviours does
it break? On the tool side, gem5 v26 ships bimodal, tournament, bi-mode, TAGE-family and perceptron predictors, but its
gshare still uses the old interface and cannot be attached to a CPU, and there is no filtered variant.

## 4. Problem definition and design

### 4.1 Question, scope and assumptions

- **Question.** At a fixed number of predictor bits, does a gshare with a per-PC bias filter have fewer conditional
  mispredictions and a higher IPC than a plain gshare?
- **Scope.** Conditional direction prediction only. The BTB, return-address stack and indirect predictor are the same
  in every configuration, and storage counts only the conditional predictor.
- **Assumptions.** One out-of-order RISC-V core in gem5 syscall-emulation mode; kernels measured in a region of
  interest without OS effects; predictor storage as a cost proxy (§12–§13 add gate-level and layout estimates).
- **Baselines.** gshare at the same storage (the strawman the filter must beat), bimodal (no history), tournament and
  bi-mode (classic interference fixes). **Upper reference:** TAGE-SC-L 64KB. There is no oracle predictor in gem5; the
  `sorted` and short-period `pattern` workloads act as near-oracle cases where every history-based predictor should reach
  ~0 MPKI.

### 4.2 FilteredGshareBP

![FilteredGshareBP datapath](../figures/fgshare_datapath.png)

<p class="figure-caption">Figure 2. FilteredGshareBP datapath (the same structure is built in the RTL, §12).</p>

Each **filter entry**, indexed by PC, holds the branch's last outcome and a run-length counter of `filter_conf_bits`
bits (default 3). The counter counts repeats of the last outcome and resets to zero when the direction changes.

- **Predict.** If the counter is saturated (7 repeats in a row), the filter predicts the last outcome and the branch
  is *filtered*. Otherwise gshare predicts as usual.
- **Update at commit.** The filter entry always updates. gshare is trained only if the branch was not filtered, or if it
  was filtered and the filter was wrong (so gshare is ready when the filter lets go).
- **History.** By default every branch shifts into the global history, as in gshare. With
  `filtered_in_history=False` (the **nh** variant), filtered branches are kept out of it.
- **Speculation.** Like gem5's gshare, the history is updated speculatively at predict time and repaired on a squash
  from the per-branch history record; filter and table updates happen only at commit.

**Storage matching.** Storage = gshare counters × 2 + filter entries × (1 + conf bits) + history bits. A filtered
gshare with N/2 counters and N/4 filter entries uses exactly the bits of a gshare with N counters
(N/2 × 2 + N/4 × 4 = 2N), and gets the same history length (log₂ N). The four budgets:

| Budget name | gshare | Filtered gshare | Bits (both) |
|---|---|---|---|
| 256 | 256 counters, 8-bit history | 128 counters + 64 filter entries, 8-bit history | 520 |
| 1,024 | 1,024, 10 bits | 512 + 256, 10 bits | 2,058 |
| 4,096 | 4,096, 12 bits | 2,048 + 1,024, 12 bits | 8,204 |
| 16,384 | 16,384, 14 bits | 8,192 + 4,096, 14 bits | 32,782 |

The bit counts come from each run's `config.ini`, not from the formula, and are identical within each pair.

**What equal storage covers.** The matched quantity is *predictor state*: counter tables, filter entries and the
history register. It does not include the metadata that travels with each in-flight branch so that the predictor can
be repaired and trained later: gem5's per-branch history record, and in hardware the `pred_meta` bundle of §12.1 and,
in CVA6, the branch-queue entries of §13.1. Filtered gshare's metadata is a little wider, because it also carries the
filter index and decision. The hardware cost of the predictor block is in §13.4–§13.5, and the cost together with
CVA6's branch queue in §13.6.

**Names.** *gshare* is the baseline; *filtered gshare* (**fgshare**, **fg** in tables) is the new predictor; **nh** is
filtered gshare with filtered branches kept out of the history. A budget is named by the gshare counter count (256,
1,024, 4,096, 16,384; or 256, 1K, 4K, 16K); storage is given in bits.

**Why a run-length counter and not a bias counter?** A 2-bit saturating counter also "is confident" about a branch that
is 75 % biased. The run-length counter only filters a branch that has just gone the same way 7 times in a row, and
drops it the moment it changes direction, which is cheaper to get wrong. This choice is revisited in §9.3.

## 5. Methodology

### 5.1 Environment and simulated system

| Item | Value |
|---|---|
| Simulator | gem5 [16] v26.0 stable (commit 9d36889) + 2 project patches, `build/RISCV/gem5.opt` |
| Simulated core | RISC-V O3 (gem5 standard library `SimpleProcessor`), 3 GHz, ROB 192, default widths; SE mode, 1 core |
| Simulated memory | 32 KiB L1I, 32 KiB L1D, 512 KiB private L2, dual-channel DDR4-2400 |
| Branch unit | gem5 defaults for BTB, RAS and indirect predictor; `instShiftAmt = 1` (rv64gc has 2-byte instructions) |
| Workload toolchain | Bootlin glibc toolchain (GCC 15.3), `-O2 -march=rv64gc -static`; QEMU 10.2.1 for reference outputs |
| Host | Intel Core Ultra 7 265H, 16 cores, 32 GB, Ubuntu 26.04 on WSL2; runs 14 at a time |
| RTL tools | Icarus Verilog 12.0, Verilator 5.032, Yosys 0.71 |
| CVA6 | `cv64a6_imafdc_sv39` at commit ba7dec142 + `src/cva6/patches/0001-fgshare-bp.patch`; Verilator 5.008; `riscv-none-elf-gcc` 13.1 with newlib |
| Cell library | ASAP7 `asap7sc7p5t_28`, RVT, typical corner (NLDM); 4×-scaled LEF and Quantus files for Innovus |
| Physical design | Cadence Genus 25.13 and Innovus 25.13 (ECSE server) |

Full snapshot: `env/system_info_20261207_1651.txt`.

### 5.2 gem5 changes (exactly what changed)

1. **gshare port** (`src/gem5/patches/0001-gshare-port.patch`). gem5 v26's `GshareBP` still derived from the old
   `BPredUnit` interface and could not be used as `conditionalBranchPred`. The patch re-bases it on
   `ConditionalPredictor` (lookup, history update, squash and commit-time update). It also changes behavior in two
   ways: unconditional branches no longer train the counters (they are always taken and only add aliasing), and a
   new `global_history_bits` parameter allows histories longer than the table index, which are XOR-folded into it.
   At the default history length (log2 of the table size) there is no folding; folding is used only in the
   history-length sweep (§10). The restored history is also masked on a squash.
2. **FilteredGshareBP** (patch 0002). A new SimObject in its own files
   (`filtered_gshare.{hh,cc}`), so the ported gshare stays untouched. Parameters: `global_predictor_size`,
   `global_history_bits`, `filter_size` (0 disables the filter), `filter_conf_bits`, `filtered_in_history`. It adds
   statistics for the filtered fraction, filter and gshare mispredictions, and gshare updates.
3. **Config** (`src/gem5/bp_se.py`). Picks the predictor and size, the ROB size and an extra decode-to-rename delay
   for the penalty sweep. gem5's `LocalBP` takes its size in bits while tournament and bi-mode take counters; the
   config converts so `--entries` always counts 2-bit counters.

### 5.3 Workloads and predicted outcomes

Seven C kernels, 13 variants. Each isolates one branch behaviour and has a prediction written before it was run.

| Variant | Branch behaviour | Predicted outcome |
|---|---|---|
| `sorted` | One data branch over sorted data: flips once | ~0 MPKI for every predictor |
| `random` | Same branch, coin-flip data | ~50 % on that branch for every predictor; nothing helps |
| `biased` | Same branch, 90 % taken at random | A 2-bit counter gets ~90 %; history adds little; filter target |
| `correlated` | Two random branches and their XOR | Bimodal misses 3 of 6 per iteration, global history 2 of 6: ratio 1.5 |
| `pattern4`…`pattern64` | Loop exit of period P (P−1 taken, 1 not taken) | Fails once per period when P exceeds the usable history |
| `interp` | Switch-based bytecode interpreter | Indirect jumps plus mixed conditionals |
| `sort` | Merge/insertion sort on random data | Hard, data-dependent compares |
| `bfs` | Breadth-first search on a random graph | Irregular branches mixed with cache misses |
| `ptrchase` | Linked-list walk larger than L2 | Control case: memory-bound, branches predictable; predictor must not matter |

### 5.4 Metrics and region of interest

Workloads built for gem5 call `m5 reset_stats` before the kernel and `m5 dump_stats` after it, and the parser uses
that first dump only. Conditional MPKI and accuracy come from committed branches (`committed_0::DirectCond`,
`mispredicted_0::DirectCond`); lookups per committed branch is a wrong-path proxy; L1 and L2 miss counts separate
branch effects from memory effects; `storage_bits` is read from `config.ini`. Every gem5 run prints the kernel's
checksum, which the parser compares with the QEMU run of the same variant. All 908 main runs match, as do the 13
smoke runs of §6.

- **Formulas.** Conditional MPKI = conditional mispredictions × 1,000 / committed instructions; accuracy =
  1 − mispredicted / committed conditional branches; IPC = committed instructions / cycles; all within the region of
  interest.
- **Averages over workloads.** MPKI is the arithmetic mean over the 13 workloads (12 on CVA6); IPC is the geometric
  mean, and relative IPC is the ratio of two geometric means.
- **Inputs.** Every input is generated by a fixed-seed xorshift generator, so every run sees the same data:

| Kernel | Default input | Seed |
|---|---|---|
| `data_branch` (`sorted`, `random`, `biased`) | 262,144 elements, one pass | 42 |
| `correlated` | 400,000 iterations | 7 |
| `pattern` (P = 4…64) | 1,000,000 iterations | – (deterministic) |
| `interp` | 3,000 runs of a fixed bytecode program | – (deterministic) |
| `sort` | 100,000 elements | 99 |
| `bfs` | 20,000 vertices × 8 edges | 5 |
| `ptrchase` | 65,536 nodes (4 MiB) | 3 |

- **Starting state.** There is no separate warm-up or fast-forward. Each program runs from its first instruction on
  the O3 core, and the input is built before `reset_stats`, so the caches and predictor enter the region of interest
  in the state input generation left them. The kernel's own branches start cold, which costs a few misses per static
  branch, against 0.36–4.7 million committed conditional branches per kernel.

gem5 is deterministic, so each configuration ran once; repeating a run gives identical statistics. Variability enters
through the workloads instead, which is why each experiment covers 13 variants.

### 5.5 Correctness checks of the new predictor

- **Reduction to gshare.** With `filter_size = 0` the filtered predictor must be the ported gshare. A standalone unit
  test compares it with a separate re-implementation of gshare on 2 sizes × 3 history lengths × 3 traces, and in gem5
  the `filter` experiment's `filter_size = 0` runs reproduce the `compare` gshare runs exactly (mispredictions and
  cycles) on all 13 workloads.
- **Speculation.** Unit tests inject wrong-path predictions and squashes between real branches; the committed
  mispredictions must not change. They don't, for both history options. The tests run under AddressSanitizer and
  UndefinedBehaviorSanitizer.
- **Mechanism.** On a synthetic trace of 40 branches that are 99 % biased plus the XOR triple, the filter cuts gshare's
  misses from 88.7 K to 38.2 K at 256 counters, 58.4 K to 33.8 K at 1 K and 32.4 K to 30.7 K at 4 K. So the design does
  what it is meant to do when there *is* aliasing pressure, and the benefit shrinks as the table grows.

### 5.6 Pre-experiment hypotheses

The hypotheses for the five gem5 sweeps were recorded in the proposal (`docs/PROPOSAL.md`) before those experiments.
The CVA6 and ASAP7 extensions were added later; their expectations and outcomes are summarized separately below. The
comparison against CVA6's stock BHT was an exploratory follow-up.

| Experiment | Hypothesis | Outcome |
|---|---|---|
| `compare` | Bimodal fails `correlated`; all fail `random`; the pattern limit sits where the history length says | Supported (§6), except plain TAGE at P = 4 |
| `size` | Diminishing returns as tables grow | Supported, but returns vanish almost immediately (§7) |
| `penalty` | Mispredictions cost more with a deeper front end and a bigger window | Depth: supported (§8). Window: no interaction (§8) |
| `filter` | Filtering helps at small tables on mixes of biased and correlated branches and fades at large tables; it does not help `random` | Mostly not supported: worse on average at every budget; fg clearly helps only `interp` at the smallest budget and `correlated` at 1K and 16K; nh also helps `bfs` at 1K and 4K and `correlated` at 256 (§9) |
| `hist` | A long history dilutes short correlations | Supported (§10) |

| Extension | Expectation | Outcome |
|---|---|---|
| CVA6 (120 runs) | The gem5 ranking holds in a real in-order core | Supported: same ranking of the per-budget means and same mechanisms; r = 0.986 across points (§13.3) |
| ASAP7 synthesis (Yosys, 9 configurations) | At equal storage the filter costs little area but lengthens the predict path | Area supported (−0.3 to +4.8 %). Predict path: fgshare from 4 % shorter to 19 % longer; nh 62–78 % longer (§13.4) |
| ASAP7 place and route (Genus/Innovus, 9) | Same as above | Area and power supported (fgshare −9 % to +3 %). The longer predict path did not hold: fgshare's is 5–11 % shorter; nh is longer only at 1K (+47 %) (§13.5) |
| CVA6 BHT comparison (exploratory) | — | The branch queue dominates: the cheapest history predictor is 5.2× the BHT's area (§13.6) |

### 5.7 Changes from the proposal

- **RTL** was optional in the proposal and became a main part: the standalone RTL, the CVA6 integration, and ASAP7
  synthesis and place and route (§12–§13). The FPGA numbers come from Yosys's Xilinx 7-series flow, not Vivado.
- **Added experiments:** the history-length sweep (`hist`) and the nh variant. The proposed sweep of the filter's share
  of the budget became the filter-size and confidence-bit sweeps of §9.4.
- **Upper reference:** TAGE-SC-L 8 KB appears only in `compare`; 64 KB is the reference everywhere else.
- **Metrics:** conditional MPKI and IPC are analyzed. Conditional accuracy, BTB hit ratio and indirect mispredictions
  are recorded for every run (`cond_accuracy`, `btb_hit_ratio`, `indirect_mispred` in `results/processed/`) but not
  analyzed, since the BTB and indirect predictor are the same in every configuration (§4.1). The squash-cycle
  statistic was unusable (§15), so wrong-path effects are measured by lookups per committed branch.

## 6. Validation and comparison of existing predictors

A preliminary smoke run (tournament at its default size, 13 runs, `results/processed/smoke.csv`) checked the setup
first; it is not counted in the 908 main gem5 runs. Nine gem5 predictors at their default sizes, 13 workloads
(`compare`, 117 runs). These sizes are not storage-matched
(4 to 512 Kbit); that comes in §7 and §9.

![Conditional MPKI heatmap](../figures/compare_cond_mpki.png)

<p class="figure-caption">Figure 3. Conditional MPKI of nine gem5 predictors at default sizes (storage in brackets).</p>

| Predictor | Kbit | random | biased | corr. | pat4 | pat8 | pat16 | pat64 | sort | bfs | Mean | IPC |
|-------------|----|----|----|----|----|----|----|----|----|----|----|----|
| bimodal | 4 | 76.9 | 16.0 | 130.6 | 52.6 | 25.6 | 12.7 | 3.1 | 38.9 | 19.4 | 29.42 | 1.276 |
| gshare | 4 | 77.4 | 16.0 | 99.4 | 0.0 | 12.8 | 6.3 | 1.6 | 39.1 | 21.5 | 21.35 | 1.436 |
| bi-mode | 48 | 77.4 | 16.1 | 92.6 | 0.0 | 12.8 | 6.3 | 1.6 | 38.2 | 20.5 | 20.68 | 1.447 |
| tournament | 58 | 77.2 | 16.1 | 88.9 | 0.0 | 0.0 | 6.3 | 1.6 | 38.1 | 13.3 | 18.83 | 1.491 |
| MPP-8K | 66 | 76.9 | 14.8 | 106.7 | 52.6 | 12.9 | 12.7 | 3.1 | 38.2 | 19.8 | 26.50 | 1.317 |
| TAGE | – | 77.3 | 15.0 | 87.2 | 26.3 | 0.0 | 0.0 | 1.6 | 37.1 | 8.9 | 19.50 | 1.470 |
| L-TAGE | – | 77.0 | 14.9 | 87.2 | 0.0 | 0.0 | 0.0 | 0.0 | 37.0 | 8.8 | 17.32 | 1.542 |
| TSL-8K | 64 | 77.0 | 14.6 | 86.8 | 0.0 | 0.0 | 0.0 | 0.0 | 36.8 | 7.7 | 17.14 | 1.546 |
| TSL-64K | 512 | 76.9 | 14.6 | 87.0 | 0.0 | 0.0 | 0.0 | 0.0 | 36.3 | 8.1 | 17.15 | 1.547 |

*Conditional MPKI; IPC is the geometric mean over all 13 workloads. TSL = TAGE-SC-L; corr. = `correlated`; pat = `pattern`.
`sorted`, `ptrchase` and `interp` are ≤ 0.3 MPKI for all predictors; `pattern32` follows `pattern16`. TAGE and L-TAGE
have no stated budget in gem5.*

**The predictions hold.**

- **`random` is flat** (76.9–77.4 MPKI): nothing predicts a coin flip.
- **`correlated` separates history from no history by exactly the predicted ratio.** Each iteration has two random
  branches (each missed half the time) and their XOR, which a global-history predictor can learn. Bimodal should miss
  3 of the 6 outcomes per two iterations and a global predictor 2: measured 130.6 / 87.0 = 1.50.
- **The pattern limit sits where the history length says.** Each loop iteration contains three conditional branches,
  so a period-P exit needs about 3P bits of global history or P bits of local history. Tournament (11-bit local history)
  fails from P = 16; bi-mode (~13-bit global) from P = 8; TAGE (up to 130 bits) only at P = 64; L-TAGE and TAGE-SC-L,
  which have a loop predictor, never. The one exception is plain TAGE at P = 4 (§14).
- **The ported gshare behaves like an 11-bit global predictor:** P = 4 is perfect (3P = 12 ≈ 11 bits) and from P = 8
  it misses exactly once per period.
- **Predictor sophistication buys IPC where branches are hard and learnable.** From bimodal to TAGE-SC-L the geometric
  mean IPC rises 21 %; 96 % of that gain (in log terms) comes from `correlated`, the pattern workloads and `bfs`, and
  none from `random`, `sorted` or `ptrchase`.

**Two workloads were wrong at first, and the predictions caught both.** The first `random` made 20 passes over the
same 32 K-element array; TAGE-SC-L learned the sequence and scored 53 MPKI on what should be a coin flip. It now makes
one pass over 256 K elements. The first `correlated` scored ~111 MPKI on every predictor including bimodal: GCC had
threaded the jumps and deleted the XOR branch. The branch is now hidden behind an empty `asm` with an input-output
operand, and the disassembly shows three separate branches.

## 7. Table size: diminishing returns

Bimodal, gshare, tournament and bi-mode at 256 to 64 K entries (`size`, 260 runs). Since `entries` means different
things for different predictors, the comparison is by storage. The predictors' sizes do not land on the same bit
counts, so this is a storage-normalized comparison at roughly equal sizes (the table groups nearby sizes), not the
bit-exact matching of §9.

![Predictors vs storage](../figures/size_summary.png)

<p class="figure-caption">Figure 4. Mean conditional MPKI and geomean IPC vs predictor storage, 13 workloads.</p>

| Storage | bimodal | gshare | bi-mode | tournament |
|---|---|---|---|---|
| ~0.1–0.3 KB | 29.42 | 22.07 / 21.43 | – | – |
| ~1 KB | 29.42 | 20.90 | 20.42 (0.8 KB) | **19.01** (0.8 KB) |
| ~3–4 KB | 29.42 | 20.02 | 20.47 (3 KB) | **18.82** (3.5 KB) |
| ~12–16 KB | 29.42 | 19.85 | 19.90 (12 KB) | **18.53** (15 KB) |
| 48–272 KB | – | – | 19.76–19.84 | **18.02** (272 KB) |

- **Returns diminish almost at once.** Bimodal does not change at all from 0.1 to 16 KB, and the others gain 1–2 MPKI
  over a 64–256× range. These kernels have tens of static branches, so even the smallest table rarely aliases. Most of
  the remaining mean is irreducible here: `random` ~77, `correlated` 87–130, `sort` ~38, `biased` 16 MPKI.
- **Tournament is best at every sampled size from ~1 KB up** (at roughly, not exactly, equal storage), 1.2–1.9 MPKI
  below gshare, because its local history learns `pattern8`
  (0.0 vs 12.8 for gshare and bi-mode at every size).
- **The only capacity effect is `bfs`:** gshare drops from 20.7 to 10.5 MPKI between 1 and 4 KB, the others at ~12 KB.
- **The smallest gshare aliases on `interp`** (5.0 vs 0.2 MPKI), which alone lowers its mean IPC from 2.39 to 2.30.
  This is the effect the bias filter targets, and §9 shows it removes it.

## 8. Misprediction penalty: pipeline depth and window size

Bimodal (weak) and TAGE-SC-L 64KB (strong) with 0, 4, 8 and 16 extra decode-to-rename cycles, and with 64 to 512 ROB
entries (`penalty`, 208 runs).

![IPC vs extra front-end cycles](../figures/penalty_depth.png)

<p class="figure-caption">Figure 5. IPC vs extra front-end cycles, bimodal vs TAGE-SC-L 64KB.</p>

| Configuration | Bimodal geomean IPC | TAGE-SC-L geomean IPC | TAGE-SC-L / bimodal |
|---|---|---|---|
| +0 cycles | 1.276 | 1.547 | 1.21× |
| +4 | 1.134 | 1.441 | 1.27× |
| +8 | 1.018 | 1.360 | 1.34× |
| +16 | 0.868 | 1.242 | **1.43×** |
| ROB 64 | 1.192 | 1.439 | 1.21× |
| ROB 128 | 1.269 | 1.543 | 1.22× |
| ROB 256 / 512 | 1.277 | 1.547 | 1.21× |

**Each extra stage costs about one cycle per misprediction.** For each workload I computed the increase in cycles
per instruction per added stage and divided it by mispredictions per instruction. The result is 0.97–1.01 cycles on
every branch-bound workload, for both predictors; `bfs` is lower (0.87–0.92), plausibly because part of its penalty
overlaps cache misses. MPKI does not change with depth (bimodal 29.42 and TAGE-SC-L 17.15 throughout), so the whole
IPC loss is the longer refill. As a result the value of a better predictor grows with depth: TAGE-SC-L's lead rises
from 21 % to 43 %, and at +16 cycles bimodal loses 50–58 % of its IPC on `pattern4`, `correlated` and `random`.
Workloads without mispredictions (`sorted`, `ptrchase`) change by at most 0.1 %.

![IPC vs ROB entries](../figures/penalty_rob.png)

<p class="figure-caption">Figure 6. IPC vs ROB entries.</p>

**The window does not interact with prediction here.** 128 entries are already enough and 512 add nothing. Shrinking
to 64 entries costs `bfs` 33 %, `interp` 26 %, `sorted` 10 % and `biased` 8 %, equally for both predictors, so the
TAGE-SC-L / bimodal ratio stays at 1.21. That loss is memory-level and instruction-level parallelism, not branch
behaviour. The hypothesis that a larger window raises the cost of a misprediction is not supported on these kernels,
whose dependence chains are short or memory-bound.

**For the filter, this means** its extra mispredictions (§9) cost about 9 cycles each on the baseline core and one more
cycle for each stage a deeper design adds.

## 9. Filtered gshare vs. gshare at equal storage

The main experiment (`filter`, 260 runs): gshare, filtered gshare (**fg**) and filtered gshare with filtered branches
kept out of the history (**nh**) at the four budgets of §4.2, plus filter-size and confidence sweeps at the 1,024
budget.

### 9.1 Headline

![Filter summary](../figures/filter_summary.png)

<p class="figure-caption">Figure 7. Mean conditional MPKI and geomean IPC relative to gshare, at equal storage.</p>

| Budget | Bits | gshare | fg | nh | IPC fg / gshare | IPC nh / gshare |
|---|---|---|---|---|---|---|
| 256 | 520 | **22.07** | 24.78 | 23.84 | 0.983 | 0.985 |
| 1,024 | 2,058 | **21.43** | 21.59 | 25.81 | 0.988 | 0.946 |
| 4,096 | 8,204 | **20.90** | 25.51 | 25.73 | 0.947 | 0.942 |
| 16,384 | 32,782 | **20.02** | 20.85 | 21.71 | 0.974 | 0.981 |

**On the workload mean, the filter loses at every budget**, by 0.2 to 4.6 MPKI and by 1–5 % IPC, although individual
workloads improve (§9.2). The nh variant also loses
everywhere. The hypothesis was that the gain is largest at small budgets and fades at large ones; instead there is no
gain to fade.

### 9.2 Per workload

![MPKI change vs gshare](../figures/filter_delta.png)

<p class="figure-caption">Figure 8. Per-workload MPKI change against gshare at equal storage (blue = better, red = worse).</p>

| Workload | 256: g / fg / nh | 1,024 | 4,096 | 16,384 |
|---|---|---|---|---|
| interp | 5.0 / **0.2** / **0.2** | 0.2 / 0.2 / 0.2 | 0.2 / 0.2 / 0.2 | 0.2 / 0.2 / 0.2 |
| correlated | 103.1 / 131.2 / **97.0** | 100.6 / **90.1** / 130.5 | 94.9 / 130.9 / 130.1 | 93.8 / **88.6** / 91.8 |
| bfs | 21.8 / 22.3 / 26.3 | 21.6 / 22.6 / **19.4** | 20.7 / 20.3 / **19.2** | 10.5 / 10.5 / 19.0 |
| biased | 16.1 / 16.0 / 16.6 | 16.0 / 16.0 / 16.6 | 16.0 / 16.0 / 16.4 | 16.1 / 20.8 / 16.3 |
| sort | 40.3 / 40.9 / 45.4 | 39.5 / 40.1 / 44.2 | 38.9 / 39.5 / 43.6 | 38.6 / 38.9 / 43.0 |
| pattern8 | 12.8 / 12.8 / 25.6 | 12.8 / 12.8 / 25.6 | 12.8 / 25.6 / 25.6 | 12.8 / 12.8 / 12.8 |
| pattern16 | 6.3 / 12.7 / 12.7 | 6.3 / 12.7 / 12.7 | 6.3 / 12.7 / 12.7 | 6.3 / 12.7 / 12.7 |
| pattern32 | 3.1 / 6.3 / 6.3 | (same at every budget) | | |
| random | 76.7 / 76.5 / 76.7 | 76.9 / 76.8 / 76.8 | 77.0 / 77.0 / 77.1 | 77.1 / 77.0 / 77.0 |

*`sorted`, `pattern4` and `ptrchase` are 0.0 everywhere.*

**Where it works: `interp` at the smallest budget.** gshare with 256 counters makes 206,898 mispredictions on
`interp`; the filtered version makes 9,021 (−96 %). The filter takes over 98 % of `interp`'s conditional branches, so
the gshare table, although half the size, is left to the few branches that need it. This is exactly the aliasing
relief the design is for. At 1,024 counters and above gshare no longer aliases on `interp`, and the benefit disappears.

**Mostly neutral: `random` and `biased`.** The filter cannot help a coin flip, and for `biased` (90 % taken at random) runs of
7 are common enough to filter half the branches but the filter and a 2-bit counter make the same mistakes. The exception is `biased` at the 16,384 budget, where fg
rises from 16.1 to 20.8 MPKI (§14).

**Where it fails: loops with long trip counts.** `pattern16`, `pattern32` and `pattern64` double their misses
at every budget. §9.3 explains why.

**Erratic: `correlated`.** At two budgets the filter helps (100.6 → 90.1, 93.8 → 88.6). At the other two it lands at
~131 MPKI, which is the bimodal value: the XOR branch is not learned at all. The nh variant is erratic in the opposite
pattern. §14 discusses this.

### 9.3 Mechanism: filtering a biased branch throws away its correlation

The predictor counts which component made each misprediction, which explains the loop failures. In `pattern16`
(1 M iterations, 62,500 periods) at the 1,024 budget:

| | gshare | Filtered gshare |
|---|---|---|
| Conditional mispredictions | 62,516 | 125,008 |
| … made by the filter | – | 125,001 |
| … made by gshare | 62,516 | 10 |
| Branches filtered | – | 54 % |

That is two misses per period, all by the filter. Each period has two biased branches: the pattern branch
(15 taken, then 1 not taken) and the wrap-around branch `if (++k == p)` (15 not taken, then 1 taken). Both reach 7
repeats and get filtered, and each is then mispredicted once per period when it flips. gshare missed only the pattern
branch: once that branch's exit enters the global history, the wrap-around branch is predicted correctly from it.
`pattern32` behaves the same (31,250 periods, 62,501 filter misses).

So the filter's confidence measures **bias**, but what gshare needs to keep is **correlation**. A branch can be both:
mostly one way, and perfectly predictable from the branches before it. Neither a run-length counter nor a 2-bit bias
counter can tell the two apart; that would need the filter to compare its own accuracy with gshare's for the branch
(as recent work does with a trial phase before suppressing updates [15]).

**Two accountings.** The component rows come from the predictor's own counters: it scores its direction decision for each branch at
commit. They sum to 125,011, three more than gem5's committed-misprediction count (125,008), which counts mispredictions
in the pipeline. The two accountings are kept separately and do not always agree. Of the 208 FilteredGshareBP runs
in `filter`, the 195 with the filter on differ from gem5's count by −2 to +19 mispredictions; this is
small in absolute terms, but relatively large when the counts are tiny (18 against 16 for nh at 1K on `pattern4`).
Of the 13 with the filter off, 11 differ by at most 1, and two differ more: 809 on `bfs` and 4,348 on `sort`
(2.0 % and 0.5 %). I did not
resolve the cause. Interaction with BTB misses is one hypothesis (a direction the predictor got wrong but a BTB miss
hid from the pipeline), but it cannot explain the run with a negative difference. The tables in this report use
gem5's count; the component counters are used only to split the misses between filter and gshare, and that split
(125,001 against 10 here) is far larger than any of these differences.

Two smaller effects add to the loss:

- **Re-entry costs.** When a filtered branch flips, it leaves the filter and gshare predicts it from an entry that was
  not trained while it was filtered (gshare learns from the filter's mistakes only).
- **Half-size table.** Every budget pays for the filter by halving the gshare table. Where there is no aliasing to
  remove, as in most of these workloads (§7), that is pure cost: `bfs` and `sort` lose 0.3–1.0 MPKI at most budgets.

### 9.4 Sensitivity: confidence bits and filter size

![Filter sensitivity](../figures/filter_sensitivity.png)

<p class="figure-caption">Figure 9. Mean MPKI vs storage for confidence bits 1–5 and filter sizes 32–256, at the 1,024 budget.</p>

| Confidence bits | 1 | 2 | 3 (default) | 4 | 5 | gshare |
|---|---|---|---|---|---|---|
| Repeats before filtering | 1 | 3 | 7 | 15 | 31 | – |
| Storage (bits) | 1,546 | 1,802 | 2,058 | 2,314 | 2,570 | 2,058 |
| Mean MPKI | 24.55 | 23.46 | 21.59 | 21.13 | **20.95** | 21.43 |

- **More confidence helps** because it filters fewer correlated branches: with 4 bits (15 repeats) `pattern16` is no
  longer filtered and returns to gshare's 6.3 MPKI; with 5 bits `pattern32` does too. 4 and 5 bits beat gshare's mean,
  but only by spending 256 and 512 more bits than the budget allows, so this is not a storage-matched win.
- **Filter size does not matter**: 32, 64, 128 and 256 entries all give 21.59. These kernels have only tens of static
  branches, so even 32 entries hold them all. A 32-entry filter needs 128 bits instead of 1,024; the bits saved could
  buy a larger gshare table (not tested; §16).

### 9.5 Keeping filtered branches out of the history (nh)

The idea, close to bias-free prediction [10], is that biased branches add little information to the history, so
leaving them out lets the same history bits reach further back. Here nh is worse than fg at three of four budgets
(mean MPKI up to 4.2 higher). Two effects show in the data:

- **It helps where long history pays:** `bfs` improves at 1,024 and 4,096 (21.6 → 19.4, 20.7 → 19.2), and the
  unit-test loop trace improved from 12.5 K misses to 32.
- **It hurts more often:** `sort` loses 4–5 MPKI at every budget and `pattern8` doubles at three budgets. When a
  filtered branch flips and leaves the filter, gshare predicts it with a history that, for nh, no longer contains the
  branches it correlates with. Whether a branch is in the history then depends on its recent run length, so the same
  program path produces different histories at different times, which spreads one branch over more table entries.

## 10. History length

gshare with 2,048 counters and 1 to 24 history bits (`hist`, 63 runs). The 11-bit runs equal the `compare` gshare runs
exactly.

![MPKI vs history length](../figures/hist_mpki.png)

<p class="figure-caption">Figure 10. gshare conditional MPKI vs history length (2,048 counters; default 11 bits).</p>

| Workload | 1 | 2 | 4 | 6 | 8 | 11 | 14 | 18 | 24 |
|---|---|---|---|---|---|---|---|---|---|
| correlated | 130.6 | **87.0** | 113.1 | 114.3 | 103.1 | 99.4 | 100.3 | 101.1 | 135.0 |
| bfs | 19.4 | 19.4 | 27.8 | 21.3 | 21.8 | 21.5 | **12.9** | 13.9 | 18.1 |
| sort | 38.6 | **38.4** | 39.6 | 41.6 | 40.3 | 39.1 | 39.8 | 59.8 | 66.1 |
| biased | **16.0** | 16.0 | 26.2 | 17.1 | 16.1 | 16.0 | 16.1 | 16.5 | 26.0 |
| pattern8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 | 12.8 |

- **Dilution.** `correlated`'s XOR branch depends on the two branches just before it. With 2 history bits gshare
  learns it and reaches 87.0 MPKI, the TAGE-SC-L 64 KB value; every extra bit spreads the same branch over more entries that each
  need training, and at 24 bits it is worse than bimodal. This is the problem TAGE's geometric history lengths solve.
- **`bfs` wants a long history** (best at 14 bits, 12.9 vs 21.5 at the default), and `sort` degrades past 14 bits.
- **gshare never learns `pattern8`** at any length up to 24. With the loop's other branches in each iteration the period
  spans about 24 history bits, and folding a 24-bit history into an 11-bit index loses the information.
- **Single-length spikes** (`biased` at 4 bits: 26.2; `bfs` at 4 bits: 27.8) with normal neighbours look like index
  collisions for particular history values.

**For the filter, this means** that the history length chosen for each budget (8–14 bits) is far from the best length
for `correlated` (2) and `bfs` (14), and the choice of history length moves MPKI by more than filtering does.

## 11. Are the changes caused by branches?

The handout asks whether performance changes come from branch behaviour rather than cache or memory effects. Four
checks say they do.

1. **Cycles track mispredictions.** Across the 117 `compare` runs, the change in cycles relative to bimodal on the same
   workload correlates with the change in conditional mispredictions with r = 0.9985, at a slope of 9.0 cycles per
   misprediction. For filtered gshare against gshare (52 pairs) it is r = 0.994 at 8.75 cycles per misprediction (nh:
   r = 0.990, 8.68). The slope is the baseline core's misprediction penalty, and §8 shows it grows by one cycle per
   added stage.
2. **Memory traffic does not change.** L2 misses are identical or nearly so across predictors: `ptrchase` 400,000 for
   all nine, `bfs` 25,554–25,556, `sort` within 1.2 %, `correlated` 986 for gshare and filtered gshare. L1D misses differ
   by at most 9 % (about 200 misses, in `correlated`), from wrong-path loads.
3. **The memory-bound control does not move.** `ptrchase` has IPC 0.0145 with every predictor and every pipeline depth.
4. **Wrong-path work follows the mispredictions.** Predictor lookups per committed branch are 2–12 % higher for the
   filtered variants (e.g. 1.92 for gshare vs 2.15 for fg at the 4,096 budget), matching their extra mispredictions.

The gem5 statistic for cycles lost to squashes was not usable (§15), so wrong-path cost is inferred from the slope and
from lookups per branch rather than measured directly.

## 12. RTL implementation

### 12.1 Specification

`src/rtl/src/filtered_gshare.sv` implements the same predictor, parameterized by gshare entries, filter entries,
history bits, confidence bits and the history option. With `FILTER_ENTRIES = 0` it is a plain gshare, so baseline and
proposal come from one source. It has three ports:

| Port | Meaning |
|---|---|
| Predict (`pred_valid`, `pred_pc`) | Same-cycle combinational table read; the speculative history shifts at the clock edge |
| Fix (`fix_valid`, `fix_meta`, `fix_taken`) | A mispredicted branch resolved: restore the history from its metadata and shift in the real outcome |
| Update (`upd_valid`, `upd_meta`, `upd_taken`) | Commit: train the filter, and gshare if not filtered or the filter was wrong |

`pred_meta` carries the branch's history, indices and filter decision (`HIST + log₂G + log₂F + 3` bits); it is the
hardware form of gem5's per-branch history record and travels with the branch to fix and commit.

### 12.2 Verification

- **Golden vectors from the gem5 model itself.** `tb/gen_vectors.cc` links the same `filtered_gshare.cc` that runs in
  gem5 and records the prediction for every committed branch on four traces (biased mix with an XOR triple, period-8
  loop, 600 aliasing branches, random), 20,000 branches each.
- **Self-checking testbench.** The RTL must give the same prediction for every branch and the same misprediction
  count. After each misprediction the testbench issues random wrong-path predictions before the fix, so a match also
  shows the history repair works and the wrong path never trains the tables.
- **Results (Icarus 12.0):** 48 / 48 runs pass (12 configurations × 4 traces), and 44 / 44 with up to 5 wrong-path
  predictions per misprediction (the 11 configurations of `configs.txt`; the RAM-style `fg512` was not rerun
  with wrong-path injection).
- **Mutation check:** 10 injected bugs are all caught, each on at least 3 of the 4 traces: no history restore on a
  fix, wrong outcome on restore, gshare trained on filtered branches, gshare not trained on filter misses, no
  run-length reset, confidence threshold off by one, filtered branches entering the history in nh (separately at
  predict and at fix), no XOR folding, and wrapping counters.
- **Lint:** Verilator 5.032 is clean apart from one intended width truncation.

### 12.3 Synthesis

Yosys 0.71, two flows: generic gates with flip-flop tables, and Xilinx 7-series with tables mapped to LUTRAM.

| Configuration | Bits | Generic cells | Generic depth | xc7 LUT | xc7 LUTRAM | xc7 depth |
|---|---|---|---|---|---|---|
| gshare 256 | 520 | 3,468 | 17 | 24 | 4 | 28 |
| filtered 128 + 64 | 520 | 3,449 | 18 | 25 | 6 | 36 |
| gshare 1,024 | 2,058 | 13,982 | 20 | 47 | 16 | 32 |
| filtered 512 + 256 | 2,058 | 13,831 | 21 | 45 | 16 | 46 |
| gshare 4,096 | 8,204 | 53,977 | 24 | 128 | 64 | 47 |
| filtered 2,048 + 1,024 | 8,204 | 53,563 | 22 | 123 | 64 | 61 |

At equal storage the smaller gshare table offsets the filter's cost in total cell count: cell counts are within ~1 %
and LUT counts within ~4 %. It does lengthen the FPGA predict path by 8–14 levels (the saturation check and the output multiplexer
sit after the filter read). Depth here is a Yosys cell count, not a timing result; §13.4–§13.5 time the two-port version of
this design on ASAP7 cells, after synthesis and after place and route. `src/rtl/cadence/` also holds Genus and Xcelium scripts for
this single-port RTL; they were supplied but not run. The Cadence flow that was run is the two-port one of §13.5
(`src/cva6/pd/`). The hardware result therefore agrees with the simulation: the filter is cheap in area, but it
buys nothing in accuracy on these workloads and may cost cycle time.

## 13. Filtered gshare in the CVA6 core

gem5 models a predictor's decisions but not its hardware. To check both in a real design, I put the predictor into
CVA6 [17], an open-source 6-stage in-order RV64GC core, and ran the workloads on its cycle-accurate Verilator model.

### 13.1 Integration

- **Where it sits.** The predictor replaces the direction prediction of CVA6's 128-entry BHT in the frontend; the BTB,
  return stack and the rest of the core are unchanged. A `+bp_mode` plusarg selects the stock BHT (bit for bit the
  original core) or the filtered gshare, and further plusargs set table sizes, history and the nh option at run time,
  so one Verilator build runs all 10 configurations.
- **Carrying the metadata.** CVA6 does not carry predictor state down the pipeline, so a 32-entry queue of in-flight
  conditional branches holds each branch's history and table indices from fetch to resolve. A mispredict restores the
  history from the queue, as the Fix port of §12.1 does. A branch that resolves without being at the queue head is
  counted as a **desync**; there were none in any run.
- **Measurement.** New performance events count resolved and mispredicted conditional branches, filtered branches,
  filter mispredictions and desyncs. The workloads run bare-metal (newlib, HTIF), with the same region-of-interest
  markers as in gem5, now reading CVA6's hardware counters.
- **One workload change.** `sorted` prepares its input with `qsort`, which took hours per run on the RTL model; the
  CVA6 build uses a counting sort that yields the same array and checksum. The measured loop is unchanged.

### 13.2 Two predictions per cycle

CVA6 fetches up to two compressed instructions per cycle, so the predictor needs two ports. The obvious design chains
the second port's history through the first port's prediction, and it nearly doubled the logic depth (Yosys, 1,024
budget, 2,058 bits):

| Configuration | Cells | Flip-flops | Logic depth |
|---|---|---|---|
| gshare, 1 port | 7,434 | 2,058 | 19 |
| gshare, 2 ports, chained | 8,876 | 2,058 | 37 |
| gshare, 2 ports, final | 8,983 | 2,058 | 22 |
| fgshare, 1 port | 7,832 | 2,058 | 20 |
| fgshare, 2 ports, chained | 9,965 | 2,058 | 38 |
| fgshare, 2 ports, final | 10,272 | 2,058 | 22 |
| nh, 2 ports, final | 10,147 | 2,058 | 39 |

The second slot is used only when the first is predicted not taken, so its history can simply assume "not taken".
A random-traffic equivalence test (200 K cycles per history mode) shows the two designs give identical predictions,
and an injected bug produced 20,751 mismatches, so the test can fail. This brings the depth back to 22. It does not
help nh, where whether the first branch enters the history depends on its own filter lookup: **the nh option costs
logic depth in a superscalar frontend**, a cost the gem5 model cannot show.

**Verification.** The two-port, runtime-sized predictor matches the gem5 C++ model on all 88 golden-vector runs (11
configurations, each built at exact size and at maximum size, 4 traces each).

### 13.3 Results

All 120 runs (CVA6's BHT, and gshare, fgshare and nh at 256, 1 K and 4 K counters, on 12 workloads) completed with
the QEMU checksum and 0 desyncs. Conditional MPKI:

| Workload | BHT | g 256 | fg 256 | nh 256 | g 1K | fg 1K | nh 1K | g 4K | fg 4K | nh 4K |
|---|---|---|---|---|---|---|---|---|---|---|
| `sorted` | 0.03 | 0.03 | 0.01 | 0.01 | 0.05 | 0.01 | 0.01 | 0.06 | 0.01 | 0.01 |
| `random` | 76.88 | 77.13 | 76.53 | 76.80 | 77.21 | 76.84 | 76.86 | 77.21 | 76.96 | 77.08 |
| `biased` | 16.01 | 16.06 | 15.98 | 17.74 | 16.02 | 15.95 | 16.67 | 16.05 | 16.01 | 16.81 |
| `correlated` | 130.61 | 90.68 | 130.78 | 97.75 | 90.25 | 88.54 | 130.58 | 87.56 | 130.70 | 130.28 |
| `pattern4` | 55.57 | 0.07 | 0.03 | 0.05 | 0.01 | 0.02 | 0.06 | 0.02 | 0.05 | 0.02 |
| `pattern8` | 27.81 | 13.93 | 13.93 | 27.86 | 13.93 | 13.93 | 27.83 | 13.92 | 35.54 | 41.55 |
| `pattern16` | 13.90 | 6.95 | 13.90 | 13.94 | 6.96 | 13.92 | 13.92 | 6.95 | 18.23 | 13.90 |
| `pattern32` | 6.95 | 3.49 | 6.96 | 7.01 | 3.50 | 6.96 | 6.97 | 3.50 | 8.45 | 6.95 |
| `pattern64` | 3.48 | 1.75 | 3.49 | 3.48 | 1.75 | 3.49 | 3.48 | 1.75 | 4.95 | 3.48 |
| `interp` | 0.36 | 0.19 | 0.21 | 0.28 | 0.18 | 0.21 | 0.17 | 0.16 | 0.20 | 0.17 |
| `sort` | 27.40 | 29.37 | 29.25 | 33.17 | 28.46 | 28.19 | 31.99 | 27.53 | 27.42 | 31.45 |
| `bfs` | 19.43 | 20.90 | 22.29 | 28.70 | 20.70 | 21.73 | 20.23 | 22.43 | 22.09 | 19.94 |
| **mean** | **31.54** | **21.71** | **26.11** | **25.57** | **21.58** | **22.48** | **27.40** | **21.43** | **28.39** | **28.47** |

![CVA6 summary](../figures/cva6_summary.png)

<p class="figure-caption">Figure 11. CVA6: mean conditional MPKI and geomean IPC (relative to gshare at the same budget) against storage.</p>

![CVA6 per-workload change](../figures/cva6_delta.png)

<p class="figure-caption">Figure 12. CVA6: change in conditional MPKI against gshare at equal storage, per workload.</p>

- **Same conclusion as gem5.** At equal storage the filter doesn't beat gshare: mean MPKI 26.1 / 22.5 / 28.4 against
  21.7 / 21.6 / 21.4, and geomean IPC 0.5–2.9 % lower. Every history-based predictor beats the stock BHT (31.5 MPKI,
  IPC 3.6 % below gshare-256), mainly on the pattern loops and `correlated`.
- **Same mechanisms.** The loop-exit branches of `pattern16`–`pattern64` stay one way for longer than the 3-bit
  confidence (7 repeats), so the filter claims them and mispredicts every exit, doubling MPKI (§9.3). On `correlated`
  fgshare lands either at gshare's level or at the no-history level of the BHT (about 130) depending on table size,
  as in gem5 (§14). nh again doubles `pattern8`.
- **Misprediction cost.** Regressing cycles on mispredictions across the 10 predictors of each workload gives 5.0–6.0
  cycles per conditional misprediction on CVA6 (it resolves branches in the execute stage).

![CVA6 vs gem5](../figures/cva6_vs_gem5.png)

<p class="figure-caption">Figure 13. The same predictor, budget and workload in gem5 (O3) and on CVA6 (RTL).</p>

**Agreement between the two models.** Over the 108 matching predictor/budget/workload points, log MPKI correlates
at r = 0.986 (log10 of MPKI, with values below 0.01 floored at 0.01 so that near-zero points do not dominate), although the cores differ (out-of-order vs in-order, train at commit vs at resolve), the binaries differ
(GCC 15 with glibc vs GCC 13 with newlib), and CVA6's history holds conditional branches only. The correlation alone does not show that the predictors rank the
same way; the per-budget means do: in both models gshare is best at every budget, nh beats fg at 256, and fg beats nh
at 1K and 4K (§9.1 and the table above). The two largest gaps are listed in §14.

### 13.4 Standard-cell synthesis (ASAP7)

The two-port predictor block was mapped onto the ASAP7 7 nm predictive standard cells [18] (RVT, typical corner)
with Yosys and ABC, and the mapped netlists were timed with the library's delay tables by a small static timing
script (`src/cva6/pd/sta.py`). The timing includes cell delays, slews and fanout loads, with ideal buffer trees on
high-fanout nets, but **no wires and no cell sizing**, so absolute numbers are approximate; the place-and-route
results of §13.5 are the reference. "Predict" is the path from `pred_pc` to
`pred_taken`, which CVA6 uses in the fetch cycle. "Max clock" here is 1 / worst path, with no I/O budget; it is
not comparable with the place-and-route clock of §13.5, which fits the predict path into 55 % of the cycle.

| Config | Bits | Flip-flops | Area (µm²) | vs gshare | Predict (ps) | Worst path (ps) | Max clock (GHz) |
|---|---|---|---|---|---|---|---|
| gshare 256 | 520 | 520 | 351.5 | — | 435 | 585 | 1.71 |
| fgshare 256 | 520 | 520 | 368.4 | +4.8 % | 461 | 587 | 1.70 |
| nh 256 | 520 | 520 | 370.6 | +5.4 % | 704 | 756 | 1.32 |
| gshare 1K | 2,058 | 2,058 | 1,375.3 | — | 576 | 741 | 1.35 |
| fgshare 1K | 2,058 | 2,058 | 1,378.7 | +0.3 % | 554 | 700 | 1.43 |
| nh 1K | 2,058 | 2,058 | 1,383.6 | +0.6 % | 941 | 984 | 1.02 |
| gshare 4K | 8,204 | 8,204 | 5,531.1 | — | 623 | 865 | 1.16 |
| fgshare 4K | 8,204 | 8,204 | 5,516.6 | −0.3 % | 741 | 838 | 1.19 |
| nh 4K | 8,204 | 8,204 | 5,517.7 | −0.2 % | 1,110 | 1,149 | 0.87 |

- **The flip-flop count equals the storage budget** in every configuration, so the storage matching of §4 holds in
  the gates.
- **Area:** the filter costs −0.3 % to +4.8 % at equal storage, as in the generic Yosys flow (§12.3); flip-flops are
  41–44 % of the area.
- **Timing:** fgshare's worst path is within 6 % of gshare's, and its predict path ranges from 4 % shorter to 19 %
  longer (4 K). **nh's worst path is 29–33 % longer** (23–25 % lower maximum clock; predict path 62–78 % longer), confirming in picoseconds the logic-depth
  cost of §13.2.

### 13.5 Place and route (Cadence Genus + Innovus)

The same 9 configurations were then synthesized with Genus and
placed, clock-tree synthesized and routed with Innovus 25.13 on ASAP7 (RVT, typical corner, ASAP7's 4×-scaled LEF
and Quantus files, 60 % initial utilization, routing on M2–M6), and a GDS was written for each
(`src/cva6/pd/run_pd.sh`, results in `results/processed/asap7_innovus.csv`, reports in
`results/raw_pd_20261210.tar.xz`). The target is 500 ps (2 GHz). As in CVA6's fetch stage, the predict path is
combinational from the PC inputs to the prediction outputs; the constraints leave it 55 % of the cycle (20 % input
delay, 20 % output delay, 5 % clock uncertainty), i.e. 275 ps. Timing is post-route with extracted wires.

| Config | Cell area after route (µm²) | vs gshare | Predict path (ps) | vs gshare | Max clock (GHz) | Register paths: slack (ps) | Power (mW) | vs gshare |
|---|---|---|---|---|---|---|---|---|
| gshare 256 | 339.1 | — | 328 | — | 1.67 | +44 | 1.66 | — |
| fgshare 256 | 349.5 | +3.1 % | 292 | −11 % | 1.89 | +66 | 1.65 | −0.5 % |
| nh 256 | 376.5 | +11.0 % | 331 | +1 % | 1.66 | +52 | 1.69 | +2.3 % |
| gshare 1K | 1,425.0 | — | 408 | — | 1.35 | +47 | 7.07 | — |
| fgshare 1K | 1,403.9 | −1.5 % | 387 | −5 % | 1.42 | +27 | 6.57 | −7.1 % |
| nh 1K | 1,668.1 | +17.1 % | 599 | +47 % | 0.92 | +43 | 8.28 | +17.2 % |
| gshare 4K | 7,147.2 | — | 552 | — | 1.00 | +17 | 27.02 | — |
| fgshare 4K | 6,482.3 | −9.3 % | 526 | −5 % | 1.05 | +6 | 25.18 | −6.8 % |
| nh 4K | 6,649.2 | −7.0 % | 558 | +1 % | 0.99 | +49 | 26.22 | −3.0 % |

"Predict path" is the worst input-to-output delay (input pin to `pred_taken` or `pred_meta`); max clock is the clock
at which it fits in 55 % of the cycle. Power is Innovus's vectorless estimate at 2 GHz and 0.7 V with its default
switching activity (0.2), clock tree included.

- **Every register-to-register path meets 2 GHz** in all 9 layouts (slack +6 to +66 ps), and so does every hold
  check. Only the same-cycle predict path misses: Genus met its 275 ps budget in 5 of the 9 configurations, but after
  routing it is 292–599 ps in all 9. The predictor's clock is therefore set by the predict path, at 0.9–1.9 GHz, and it
  falls as the table grows (gshare 1.67 → 1.35 → 1.00 GHz).
- **fgshare is no worse than gshare after place and route**: its predict path is 5–11 % shorter, its area −9.3 % to
  +3.1 % and its power −7 % to −0.5 %. This is a little more favourable than the wire-less Yosys result above
  (where fgshare's 4K predict path was 19 % longer); with one run per configuration, differences of 5–10 % between
  configurations are within what the tools' optimization alone can produce, so the conclusion is "the same", not
  "better".
- **nh is the expensive variant only at 1K** here (+47 % predict path, +17 % area and power). At 256 and 4K, Genus and
  Innovus bring its predict path within about 1 % of gshare's. Genus already missed timing on nh 1K (−122 ps), so this is
  where the serial filter lookup of §13.2 costs most; the Yosys numbers above show the cost at every size.
- **Area:** routing, buffering and timing repair add 10–29 % to the Genus cell area; final cell density is
  66–77 %. Genus's own areas differ from the Yosys/ABC areas above by −15 % to +6 %.
- **Power** grows with the flip-flops (about 3.3 mW per 1,000 at 2 GHz): internal 52–57 %, switching 43–48 %,
  leakage about 0.02 % at RVT and the typical corner.
- **The layouts are not DRC-clean:** `verify_drc` finds 620 (256) to 30,133 (4K) violations, 95–98 % of them via
  enclosure on V3 and V5; the rest are end-of-line and other spacing violations, mostly on M2, plus a few
  via-in-pin and, at 4K, one short and one cut-spacing violation. `verifyConnectivity` finds no open signal net, only stubs on the power
  rails. The numbers above are valid for comparing the configurations; the layouts are not tape-out ready.

![ASAP7 layouts of gshare 1K and fgshare 1K](../figures/asap7_layout_1024.png)

<p class="figure-caption">Figure 14. Routed ASAP7 layouts at the same storage (2,058 bits): gshare with 1,024 counters (core 2,002 µm²) and fgshare with 512 counters and a 256-entry filter (core 2,015 µm²), each about 45 × 45 µm. Inputs on the left, outputs on the right, clock and reset at the top.</p>

### 13.6 Against CVA6's own predictor

The table above compares predictors at equal storage. The baseline a CVA6 designer starts from is different: the
core's own BHT (`core/frontend/bht.sv`, 128 two-bit counters, two predictions per fetch, 384 flip-flops). It is
updated directly from the resolved PC, so it needs nothing else. The history-based predictors need the in-flight
branch queue of §13.1 (`fgshare_bp.sv`, 32 entries holding each branch's 64-bit PC and its index and history
metadata) to train at resolve. Both were synthesized with Yosys as in §13.4 (not placed and routed): the BHT exactly as CVA6 instantiates it,
and each predictor together with its queue (`src/cva6/pd/synth_cva6_bp.sh`; `sv2v` converts CVA6's
SystemVerilog packages for Yosys). Accuracy and IPC are the 12-workload means from §13.3.

| Design | Flip-flops | Cells | Area (µm²) | × BHT | of which queue (µm²) | Predict (ps) | Worst path (ps) | CVA6 MPKI | CVA6 IPC |
|---|---|---|---|---|---|---|---|---|---|
| CVA6 BHT | 384 | 3,911 | 437.5 | 1.0 | — | 642 | 1,129 | 31.5 | 0.666 |
| gshare 256 + queue | 3,168 | 20,203 | 2,284.1 | 5.2 | 1,933 | 389 | 1,706 | 21.7 | 0.691 |
| fgshare 256 + queue | 3,328 | 20,413 | 2,318.7 | 5.3 | 1,950 | 419 | 1,666 | 26.1 | 0.680 |
| nh 256 + queue | 3,360 | 20,082 | 2,326.8 | 5.3 | 1,956 | 697 | 1,646 | 25.6 | 0.680 |
| gshare 1K + queue | 4,836 | 27,160 | 3,363.6 | 7.7 | 1,988 | 495 | 1,642 | 21.6 | 0.692 |
| fgshare 1K + queue | 5,060 | 29,535 | 3,519.6 | 8.0 | 2,141 | 506 | 1,773 | 22.5 | 0.689 |
| nh 1K + queue | 5,092 | 30,340 | 3,556.8 | 8.1 | 2,173 | 914 | 1,906 | 27.4 | 0.677 |
| gshare 4K + queue | 11,112 | 61,471 | 7,794.4 | 17.8 | 2,263 | 568 | 1,792 | 21.4 | 0.693 |
| fgshare 4K + queue | 11,400 | 65,010 | 7,991.9 | 18.3 | 2,475 | 666 | 1,709 | 28.4 | 0.673 |
| nh 4K + queue | 11,432 | 65,534 | 7,955.3 | 18.2 | 2,438 | 1,116 | 1,819 | 28.5 | 0.674 |

"Of which queue" is the area over the bare predictor of §13.4 (the queue, its control and the CVA6 glue); IPC is the
geometric mean.

- **The cheapest history predictor is 5.2× the BHT's area,** and most of that is the queue, not the tables: at 256
  counters the queue is 85 % of the area (1,933 of 2,284 µm²), at 4 K still 29 %. It adds 2,650–3,230 flip-flops, of
  which 2,048 hold the branch PCs.
- **For that area, gshare 256 cuts CVA6's MPKI by 31 % (31.5 → 21.7) and raises IPC by 3.8 %.** The larger tables buy
  almost nothing more on these kernels (21.4 MPKI at 4 K for 3.4× the area of gshare 256), and the filter, which
  costs almost no area of its own (§13.4), does not beat gshare at any size on CVA6 (§13.3).
- **Timing:** the predict paths of gshare and fgshare (389–666 ps) are in the same range as the BHT's (642 ps); nh's
  are longer (697–1,116 ps), as in §13.4. The worst path of every queued design (1.64–1.91 ns) is the training path,
  traced with `STA_TRACE=1`: read the queue head (32-to-1 multiplexer of 64-bit PCs), compare it with the resolved PC,
  then update the counters, all in one cycle. The BHT's worst path is also its update (1.13 ns, resolved PC to
  counter). With wires, a real CVA6 clock would need that training path pipelined (register the resolved branch,
  update a cycle later), which the predictor tolerates.
- **Cheaper queue, not tried:** the 64-bit PC in each entry is there for the order check that counts desyncs (zero
  in all 120 runs, §13.1). A few PC bits, or none, would remove most of the 2,048 PC flip-flops and shorten the
  training path. This is a design note; I did not synthesize it.

## 14. Anomalies and open questions

1. **Plain TAGE mispredicts `pattern4`** (26.3 MPKI, exactly half of bimodal's 52.6) while it predicts periods 8–32
   perfectly; MPP-8KB is also worse at P = 4 than at P = 8. TAGE-SC-L and L-TAGE get P = 4 right. A plausible cause is
   TAGE's minimum history length interacting with a 12-branch period, but I did not isolate it.
2. **`correlated` under the filter is bimodal-level at two of four budgets** (131 MPKI, so the XOR branch is not
   learned at all) and better than gshare at the other two; nh shows the opposite pattern. Since bias and confidence
   behave the same at every budget, the likely cause is the index: the filtered table is half the size with the same
   history length, so the history is folded differently, and particular (PC, history) combinations may collide. This is
   a hypothesis; the same kind of single-point spike appears in the `hist` sweep (§10).
3. **nh doubles `pattern8`** at three budgets, opposite to the unit-test loop trace where it removed nearly all misses.
   The RTL vectors give a hint: the period-8 loop with its back-edge jump needs 16 history bits, which only the
   16,384 budget (14 bits) comes close to.
4. **`biased` and `bfs` at the 16,384 budget:** fg makes `biased` worse (16.1 → 20.8) and nh makes `bfs` worse
   (10.5 → 19.0), at the budget where filtering should matter least. Not explained.
5. **Two gaps between gem5 and CVA6** (§13.3). The filtered predictors at 4 K counters are worse on CVA6 than in gem5 on
   the pattern loops (`pattern8`: fg 25.6 → 35.5, nh 25.6 → 41.6). And gem5's gshare at 256 counters on `interp` gives
   5.04 MPKI, against 0.2 at every other size in gem5 and 0.16–0.19 on CVA6. Neither was investigated.

## 15. Limitations

- **Microbenchmarks, not SPEC.** Each kernel isolates one behaviour, and together they have only tens of static
  branches, so there is almost no capacity aliasing (§7). Update filtering was proposed and evaluated on programs with
  thousands of static branches [8], where the picture may differ. The results here show mechanisms, not expected gains
  on real applications.
- **Simulation scope.** One core in syscall-emulation mode, no OS, kernel-only region of interest, one microarchitecture.
- **Pipeline depth is modelled as extra decode-to-rename delay.** It raises the refill cost of a misprediction, but a
  real deeper pipeline would also change other latencies.
- **No direct wrong-path cycle count.** The squash-cycle statistic the parser reads is 0 in every run (the stat name
  changed in gem5 v26); the misprediction cost is inferred from regressions instead (§11).
- **No oracle predictor**; TAGE-SC-L 64KB is the upper reference and some workloads act as near-oracle cases.
- **`compare` is not storage-matched**, and `size` compares predictors at roughly equal, not identical, storage; only
  `filter` and the CVA6 sweep match bits exactly.
- **One design point for the filter.** Run-length confidence only; no agreement-based, accuracy-based or tagged filter.
- **RTL:** single-cycle combinational table read (suits small tables); one branch in flight in the standalone
  testbench (the CVA6 runs exercise many in flight); Yosys depth is not timing. The ASAP7 layouts of §13.5 are not DRC-clean
  (via-enclosure violations), have follow-pin power rails only, and their power is a vectorless estimate (default
  switching activity), not one from simulated activity; one place-and-route run per configuration.
- **CVA6 scope.** Bare-metal runs of the same kernels on one in-order core configuration; only the direction
  predictor is changed, and it replaces the BHT rather than combining with it. Three budgets instead of four; the
  `ptrchase` workload and the 16 K budget were dropped to keep RTL simulation time manageable.
- **gem5 SE mode corrupts `argv`** for static RISC-V glibc binaries; arguments are compiled into each binary instead,
  and every run's checksum is compared with QEMU to catch any similar corruption.

## 16. Next steps

1. **Real programs.** Run a subset of SPEC CPU or MiBench-style programs with thousands of static branches, where
   capacity aliasing actually occurs, ideally with simpoints to keep runs short.
2. **A correlation-aware filter.** Filter a branch only after the filter has been more accurate than gshare for it for
   some time, so biased-but-correlated branches (the loop case of §9.3) stay with gshare.
3. **Spend the saved bits.** A 32-entry filter performs like a 256-entry one here; allocate the bits it saves to gshare
   (more counters or a longer history within the same budget) and re-run the storage-matched comparison. A
   full-size table does not fit: 1,024 counters plus a 32-entry filter and the history need 2,186 bits, against
   2,058.
4. **Choose history length per budget**, since it moves MPKI more than filtering; or compare against a predictor that
   handles history length itself (TAGE) at the same storage.
5. **Explain the open anomalies** of §14 by tracing indices for the affected branches.
6. **Fix the squash-cycle statistic**; clean the via-enclosure DRCs of the ASAP7 layouts, and estimate their power
   with switching activity from the CVA6 runs instead of the default.
7. **Shrink the CVA6 branch queue** (a short PC tag instead of the full 64-bit PC) and pipeline its training path,
   then repeat the comparison with CVA6's BHT (§13.6).

## 17. Reproducibility

Repository: <https://github.com/RashidShabab/ecse6320_project_track_B>, revision tagged `submission`.
The main steps are below; the README lists every step, including unpacking the raw archives and the ASAP7
synthesis and place-and-route flows.

```bash
# gem5 v26 stable with both patches
cd ~/gem5 && git checkout -b bp-project 9d36889
git am <repo>/src/gem5/patches/0001-gshare-port.patch <repo>/src/gem5/patches/0002-filtered-gshare.patch
scons build/RISCV/gem5.opt -j$(nproc)

cd <repo>
make && make check && make test && make env
for e in compare filter hist size penalty; do python3 scripts/run_matrix.py $e -j14; done
make parse plots
make rtl-sim rtl-synth

# CVA6 (upstream ba7dec142 + src/cva6/patches/0001-fgshare-bp.patch; see src/cva6/README.md)
make -C src/cva6/sw
python3 scripts/run_cva6.py -j10 && python3 analysis/parse_cva6.py && python3 analysis/plot_cva6.py
```

Every experiment's per-run results are in `results/processed/<experiment>.csv` (one row per run, with the checksum
check and storage bits), the sweep logs in `results/logs/`, and the figures in `figures/`. Raw gem5 output (785 MB) is in
the repository as `results/raw_20261210.tar.xz` (12 MB), and the Genus/Innovus reports and logs as `results/raw_pd_20261210.tar.xz`; for CVA6 only each run's console output is kept (the testbench's instruction traces, 141 GB,
were deleted). The full repository layout is in the README. Figure 15 shows every experiment in the order it was run, including
the runs that were superseded and why.

![Experiment timeline](../figures/experiment_timeline.png)

<p class="figure-caption">Figure 15. Experiments in chronological order. Solid boxes completed; dashed boxes were superseded or stopped. Arrows mark a result that led to the next run.</p>

## 18. Conclusion and lessons learned

On these workloads, spending part of a fixed predictor budget on a bias filter does not pay. The filter does exactly
what it was designed to do when two branches alias in a small table, but such aliasing barely exists in kernels with
tens of static branches, and the filter has a cost the original idea did not emphasize: a branch that is biased can
still be correlated, and filtering it throws the correlation away. Giving the same bits to a larger gshare, choosing a
better history length, or using a local-history component all do more. A deeper pipeline makes every one of the
filter's extra mispredictions more expensive, at one cycle per stage. The same result holds inside a real core: on
CVA6 the filter loses for the same reasons, and building it there showed a hardware cost the simulator could not,
since a second prediction port nearly doubles the logic depth unless its history is decoupled, and training at resolve
needs a branch queue that, at small sizes, is larger than the predictor itself.

Lessons:

- **Predict before you run.** Both flawed workloads, the predictor size-unit bug and the gshare port's behaviour were
  only caught because each result had a number to disagree with.
- **Match storage, and count the new structure's bits.** Against an unmatched baseline the filter would have looked
  better; at equal bits it loses.
- **Instrument the mechanism, not just the outcome.** Counting which component mispredicted turned "loops get worse"
  into an exact explanation (two misses per period, both by the filter) and corrected my first guess.
- **Check a simulator result on a second model.** The CVA6 runs reproduced the gem5 ranking of the per-budget means (and r = 0.986 across points), which
  makes the conclusion stronger than either model alone; they also exposed what gem5 cannot show, such as the
  two-port logic depth.
- **Workload choice decides what can be seen.** Microbenchmarks are good at explaining mechanisms and bad at
  measuring a capacity-pressure optimization.

## 19. AI-use note

I used Claude (Anthropic) through Claude Code as a coding, analysis and writing assistant inside the project folder.
I set the question and scope and made each decision listed below; Claude wrote most of the code and text, ran the
tools, and reported results back for those decisions. I verified its work, checked the results, and gave further
inputs and directions from my own knowledge.

### 19.1 Division of work

| Stage | What the AI did | What I decided or did |
|---|---|---|
| Proposal and design | Drafted the proposal (gshare port plus a storage-matched filtered gshare) | Chose Topic 4, RISC-V and a solo project; gave further inputs from my own knowledge; approved the proposal |
| gshare port (0001) | Wrote the port to the gem5 v26 interface and its validation against theory | Verified the port; approved it as step 1 of the modification |
| FilteredGshareBP (0002) | Wrote the C++ predictor, SimObject, `apply.py` and unit tests from the proposal's design | Verified the design and the storage-matching rule, and approved them |
| Workloads and config | Wrote the 7 kernels with a predicted outcome for each, the gem5 config script and the QEMU checksum check | Checked the results against the predicted outcomes |
| Experiments | Wrote `run_matrix.py`, ran the sweeps and checked every checksum | Agreed the order of the experiments; checked the results and gave further directions |
| RTL | Wrote the SystemVerilog predictor, testbench, vector generator, Python transcription and synthesis scripts; ran simulation, mutation tests, lint and synthesis | Asked for the RTL path and for an editable block diagram of the module; verified the simulation and synthesis results |
| CVA6 integration | Wrote the two-port predictor, the CVA6 changes, branch queue, bare-metal runtime, sweep runner, parser and plots; found and fixed the two-port depth problem | Asked for the CVA6 integration; reduced the matrix (dropped the 16 K budget and `ptrchase`); chose 10 parallel runs; approved the counting-sort setup for `sorted`; checked the results |
| Physical design | Wrote the Cadence Genus/Innovus flow and fixed it after the first run, and the Yosys ASAP7 flow with its timing script; ran the 9 Yosys syntheses, and the CVA6 BHT and queued-predictor syntheses with `sv2v`; parsed and summarized the Innovus reports | Chose ASAP7 as the cell library and the predictor block (not all of CVA6) as the scope; asked for the comparison with CVA6's own BHT; ran Genus and Innovus on the ECSE server and chose the Innovus routing settings (M2–M6, track and via-in-pin options, CCOpt through `clock_opt_design`); checked the PD flows and their results, and gave further directions |
| Analysis and writing | Wrote the plotting scripts, computed the tables and regressions, proposed interpretations, drafted this report and the README | Asked for the experiment timeline and the LaTeX results section; checked the results and interpretations, and gave further inputs and directions from my own knowledge |

### 19.2 AI errors found during the project

| # | What the AI got wrong | How it was caught | Outcome |
|---|---|---|---|
| 1 | Explained the filter's loop failure as "gshare misses again while the filter relearns" (lab notes) | The filter/gshare misprediction counters while writing this report: gshare makes 10 misses in total | Corrected to the wrap-around-branch mechanism (§9.3) |
| 2 | Penalty sweep config did not size gem5's O3 time buffers; all 52 deep-pipeline runs panicked at tick 0 | `FAIL` lines in the sweep log | Buffers sized to the delay (capacity only); 52 runs rerun |
| 3 | Two job-queue scripts waited on `pgrep -f` patterns that matched their own command line, so the queued sweeps never started | Status checks showed no gem5 processes | Jobs started directly |
| 4 | A first scons build "succeeded" because a trailing `echo` hid the real exit status (scons was not on the PATH) | No binary was produced | Built inside the Python venv that has scons |
| 5 | Picked a plot colour for bi-mode too close to gshare's for readers to tell apart | The palette validator | Recoloured; all four-predictor figures pass |
| 6 | Committed lines that another concurrent session had added to the README | Review of the commit | Commit amended |
| 7 | The CVA6 runner counted runs killed by the system as finished (the testbench prints SUCCESS on SIGTERM), so 53 runs looked complete when 28 were | The results parser found runs without a checksum | Stricter completion check; the 25 runs rerun |
| 8 | Started the CVA6 sweep with 15 parallel simulations, which ran out of memory (2.3 GB each) | The sweep was stopped by the memory limit | Restarted with 10 in parallel |
| 9 | The first ASAP7 mapping used the largest flip-flop cell and left high-fanout nets unbuffered, which made the first timing numbers meaningless | Cell report and slews far outside the library tables | Smaller flip-flop allowed; ideal buffer trees modelled in `sta.py` |

### 19.3 What was verified independently of the AI's reasoning

- Every gem5 and CVA6 run's checksum against QEMU; the `filter_size = 0` regression against gshare in unit tests and
  in gem5; unit tests with wrong-path injection under sanitizers.
- The RTL against the gem5 model's own vectors, with mutation testing; the CVA6 predictor against the same vectors
  (88/88); the two-port design against the chained one by an equivalence test that an injected bug fails.
- Each workload against a predicted outcome before its results were used; this caught two flawed workloads and a
  size-unit bug.
- In ASAP7, the flip-flop count against the storage budget of every configuration; for the CVA6 BHT, that exactly the
  index bits of the PC (6 for prediction, 7 for update) reach the logic after `sv2v` conversion.

## 20. References

1. J. E. Smith, "A study of branch prediction strategies," *Proc. 8th ISCA*, 1981; reprinted in *25 Years of ISCA:
   Selected Papers*, 1998, pp. 202–215. [doi:10.1145/285930.285980](https://doi.org/10.1145/285930.285980)
2. T.-Y. Yeh and Y. N. Patt, "Two-level adaptive training branch prediction," *Proc. MICRO-24*, 1991, pp. 51–61.
   [doi:10.1145/123465.123475](https://doi.org/10.1145/123465.123475)
3. S. McFarling, "Combining branch predictors," Digital Western Research Laboratory, Technical Note TN-36, 1993.
4. P.-Y. Chang, E. Hao, T.-Y. Yeh and Y. N. Patt, "Branch classification: a new mechanism for improving branch
   predictor performance," *Proc. MICRO-27*, 1994, pp. 22–31.
   [doi:10.1109/MICRO.1994.717404](https://doi.org/10.1109/MICRO.1994.717404)
5. E. Sprangle, R. S. Chappell, M. Alsup and Y. N. Patt, "The agree predictor: a mechanism for reducing negative branch
   history interference," *Proc. 24th ISCA*, 1997, pp. 284–291.
   [doi:10.1145/264107.264210](https://doi.org/10.1145/264107.264210)
6. C.-C. Lee, I.-C. K. Chen and T. N. Mudge, "The bi-mode branch predictor," *Proc. MICRO-30*, 1997, pp. 4–13.
   [doi:10.1109/MICRO.1997.645792](https://doi.org/10.1109/MICRO.1997.645792)
7. P. Michaud, A. Seznec and R. Uhlig, "Trading conflict and capacity aliasing in conditional branch predictors,"
   *Proc. 24th ISCA*, 1997, pp. 292–303. [doi:10.1145/264107.264211](https://doi.org/10.1145/264107.264211)
8. P.-Y. Chang, M. Evers and Y. N. Patt, "Improving branch prediction accuracy by reducing pattern history table
   interference," *Proc. PACT*, 1996, pp. 48–57. [doi:10.1109/PACT.1996.554029](https://doi.org/10.1109/PACT.1996.554029)
9. G. H. Loh and D. A. Jiménez, "Reducing the power and complexity of path-based neural branch prediction,"
   *Workshop on Complexity-Effective Design (WCED)*, 2005.
10. D. Gope and M. H. Lipasti, "Bias-free branch predictor," *Proc. MICRO-47*, 2014, pp. 521–532.
    [doi:10.1109/MICRO.2014.32](https://doi.org/10.1109/MICRO.2014.32)
11. A. Seznec and P. Michaud, "A case for (partially) TAgged GEometric history length branch prediction," *Journal of
    Instruction-Level Parallelism*, vol. 8, 2006.
12. A. Seznec, "TAGE-SC-L branch predictors again," *5th Championship Branch Prediction (CBP-5)*, 2016.
13. D. A. Jiménez, "Multiperspective perceptron predictor," *5th Championship Branch Prediction (CBP-5)*, 2016.
14. D. Schall et al., "The last-level branch predictor," *Proc. MICRO-57*, 2024, pp. 464–479.
    [doi:10.1109/MICRO61859.2024.00042](https://doi.org/10.1109/MICRO61859.2024.00042)
15. E. Behrendt et al., "Taming wild branches: overcoming hard-to-predict branches using the Bullseye predictor,"
    arXiv:2506.06773, 2025. [arxiv.org/abs/2506.06773](https://arxiv.org/abs/2506.06773)
16. J. Lowe-Power et al., "The gem5 simulator: version 20.0+," arXiv:2007.03152, 2020.
    [arxiv.org/abs/2007.03152](https://arxiv.org/abs/2007.03152)
17. F. Zaruba and L. Benini, "The cost of application-class processing: energy and performance analysis of a
    Linux-ready 1.7-GHz 64-bit RISC-V core in 22-nm FDSOI technology," *IEEE Trans. VLSI Systems*, vol. 27, no. 11,
    pp. 2629–2640, 2019. [doi:10.1109/TVLSI.2019.2926114](https://doi.org/10.1109/TVLSI.2019.2926114)
18. L. T. Clark et al., "ASAP7: a 7-nm finFET predictive process design kit," *Microelectronics Journal*, vol. 53,
    pp. 105–115, 2016. [doi:10.1016/j.mejo.2016.04.006](https://doi.org/10.1016/j.mejo.2016.04.006)
