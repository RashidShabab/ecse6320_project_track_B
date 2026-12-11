# AI-use note

The full note, with the division of work and the list of AI errors found, is §19 of the report:
[report/Report.md](../report/Report.md#19-ai-use-note) (also in `Report.pdf`).

## Tools
Claude (Anthropic), through Claude Code, used as a coding, analysis and writing assistant inside the
project folder.

## What the AI did
- **gshare port (`0001`)** to the gem5 v26 `ConditionalPredictor` interface, with its validation.
- **`FilteredGshareBP` (`0002`):** the C++ predictor, the Python SimObject class, `apply.py` and the
  standalone unit tests, from the design in `docs/PROPOSAL.md`.
- **Workloads, gem5 config and scripts:** the kernels, `src/gem5/bp_se.py`, `scripts/run_matrix.py`,
  `analysis/parse_stats.py` and the plotting scripts; it ran the sweeps.
- **RTL (`src/rtl/`):** the SystemVerilog predictor, testbench, golden-vector generator, the Python
  transcription used to check the RTL equations, and the synthesis scripts.
- **CVA6 (`src/cva6/`):** the two-port, runtime-sized predictor, the CVA6 glue and branch queue, the
  frontend, performance-counter and testbench changes, the bare-metal runtime, the sweep runner,
  parser and plots; it found the two-port logic-depth problem and wrote the equivalence test.
- **Physical design (`src/cva6/pd/`):** the Cadence Genus/Innovus flow (run by me on the ECSE server, where I
  chose the Innovus routing settings; it fixed the flow after the first run and summarized the
  reports) and the Yosys ASAP7 flow with its
  timing script, which it ran for all 9 configurations.
- **Documents:** drafts of the report, the READMEs and the lab notes.

## What I decided
The topic, ISA and scope; approving the proposal; adding the RTL and CVA6 work; reducing the CVA6
matrix (no 16 K budget, no `ptrchase`); the counting-sort setup for `sorted` on CVA6; ASAP7 as the
cell library, with the predictor block as the synthesis scope.

## What was independently verified
- The filtered predictor with `filter_size=0` gives the same miss counts as a separate
  re-implementation of the ported gshare (unit test), and in gem5 the same mispredictions as
  `gshare-e2048` from `compare`.
- Unit tests with injected wrong-path branches and squashes give the same committed misses as
  without them; the tests run under AddressSanitizer and UndefinedBehaviorSanitizer.
- Every gem5 and CVA6 run's checksum is compared with QEMU.
- Workload behaviour is checked against a predicted outcome before results are used; this caught
  two flawed workloads and a size-unit bug (see `docs/NOTES.md`).
- The RTL and the CVA6 predictor match the gem5 C++ model's golden vectors (48/48 and 88/88), with
  mutation testing; every CVA6 run reports 0 queue desyncs; the two-port design passes an
  equivalence test that an injected bug fails.
- In ASAP7, every configuration's flip-flop count equals its storage budget.
