# Proposal: Filtering Biased Branches out of gshare under a Fixed Storage Budget

ECSE 6320 Track B, Topic 4 (gem5-based branch prediction) · Rashid Shabab (solo) · DRAFT 2026-11-19

## 1. Problem statement
A gshare predictor indexes one table of 2-bit counters with (PC XOR global history). Every
branch writes into that table, including the many branches that almost always go the same
way. Those easy branches take up entries and alias with the hard, history-dependent branches,
and the problem gets worse as the table shrinks. **Question:** with the total predictor
storage held fixed, does it pay to spend part of it on a small per-PC bias filter, so that
strongly biased branches stop updating the gshare table?

## 2. Motivation
- Branch mispredictions cost a full pipeline refill. The deeper the pipeline and the larger
  the instruction window, the more each misprediction costs.
- Small predictors still matter: little cores, embedded RISC-V cores (such as CVA6) and
  first-level fast predictors that sit in front of a larger, slower one.
- Filtering is cheap to build in hardware: one small table and one gate on the update path.

## 3. Related work (to expand in the report)
- Smith (1981): bimodal 2-bit counters. Yeh & Patt (1991): two-level adaptive prediction.
- McFarling (1993): gshare and the tournament (combining) predictor.
- Chang, Hao & Patt (1996), "Branch classification" and filtering of highly biased branches;
  the agree predictor (Sprangle et al., 1997) and bi-mode (Lee et al., 1997) attack the same
  aliasing problem in other ways.
- Seznec (2006–2016): TAGE, L-TAGE and TAGE-SC-L, the current state of the art, used here as
  the upper reference.
- **Gap:** gem5 v26 ships bimodal, tournament, bi-mode, TAGE and perceptron predictors, but
  its gshare was never ported to the current `ConditionalPredictor` interface and cannot be
  attached to a CPU. There is no filtered variant either.

## 4. Approach
1. **Port gshare** to gem5 v26's `ConditionalPredictor` interface. This restores a working
   baseline and is checked against hand-computed results on microbenchmarks.
2. **Add a filtered gshare (`FilteredGshareBP`).** A small bimodal table with a short
   confidence counter per entry sits in front of the gshare table. When an entry is confident
   its prediction is used and the gshare table is not updated. Otherwise gshare predicts and
   both tables are updated. The total bits are kept equal to the plain gshare it is compared
   against.
3. **Optional RTL:** the filtered predictor in SystemVerilog with a testbench and Vivado
   resource and timing numbers, if time allows.

## 5. Baselines and upper bound
- Bimodal (LocalBP) and tournament at matched storage. Gshare (ported) at matched storage.
- TAGE-SC-L 8 KB and 64 KB as the "what the state of the art reaches" reference.
- Sorted and periodic inputs act as near-oracle cases (every predictor should reach ~0 MPKI).

## 6. Workloads (in `src/workloads/`, rv64gc, static)
| Workload | Branch behavior | Role |
|---|---|---|
| data_branch sorted / random / biased | trivial / coin-flip / 90 % biased | sanity check; random is the "can't help" case |
| correlated | XOR of two earlier branches | global history must win over bimodal |
| pattern P | periodic pattern of period P | measures each predictor's effective history length |
| interp | switch-based bytecode interpreter | indirect jumps plus mixed conditionals |
| sort | merge/insertion sort on random data | realistic, hard data-dependent comparisons |
| bfs | graph search on a random graph | irregular branches mixed with cache misses |
| ptrchase | linked-list walk much larger than L2 | control case: memory-bound, predictable branches |

## 7. Metrics
- Conditional-branch MPKI and accuracy, plus BTB and indirect mispredictions.
- IPC and cycles in the region of interest.
- Wrong-path effects: squashed instructions and fetch cycles lost to mispredictions.
- Storage in bits for every configuration, as the hardware-cost estimate.
- To show an IPC change really comes from branch behavior, compare the drop in
  misprediction cycles with the IPC change, check that L1/L2 miss counts stay the same, and
  confirm the predictor choice does not move ptrchase.

## 8. Experiments
1. **Validation:** microbenchmarks against expected behavior, e.g. bimodal fails on
   correlated, every predictor fails on random, and the pattern-period limit sits where the
   history length says it should.
2. **Comparison** of existing predictors across all workloads.
3. **Table-size sweep** (256 to 64 K entries) to find where returns diminish.
4. **Misprediction penalty:** sweep pipeline depth (extra front-end stages) and ROB size.
5. **Filtered gshare vs. gshare** at equal storage across the size sweep, plus a sweep of
   the filter's share of the budget.

## 9. Expected contribution
A working gshare in gem5 v26 and a filtered-gshare predictor with a storage-matched
evaluation. The evaluation shows where filtering helps (small tables, mixes of biased and
correlated branches) and where it doesn't (random branches, large tables where aliasing is
already rare).

## 10. Risks and mitigations
| Risk | Mitigation |
|---|---|
| Slow O3 simulations | Kernel-only measurement (m5 reset/dump), inputs sized for under ~50 M instructions, runs in parallel on 16 cores |
| Filtering gives no gain | A clean negative result is acceptable; the analysis explains why (e.g. TAGE-like tagging already removes aliasing) |
| gem5 interface pitfalls (speculative history, squash) | Validate on microbenchmarks first; compare the ported gshare with the published behavior of the original |
| RTL runs out of time | Optional; dropped first |

## 11. Timeline
| Dates | Milestone |
|---|---|
| Nov 19–23 | Build gem5, validation runs, existing-predictor comparison |
| Nov 24–30 | Port gshare, size and penalty sweeps |
| Dec 1–6 | Filtered gshare, storage-matched evaluation, sensitivity |
| Dec 7–11 | Plots, report, README, AI-use note; RTL if time allows |
