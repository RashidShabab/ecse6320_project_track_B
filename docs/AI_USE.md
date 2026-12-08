# AI-use note

_Draft written with Claude's help, from what is recorded in the repository. The author
must check it and complete the parts marked TODO before submission._

## Tools
Claude (Anthropic), used as a coding and writing assistant inside the project folder.

## What the AI did
- **gshare port (`0001`).** Co-written with Claude (the commit carries a `Co-Authored-By`
  trailer). _TODO: say which parts you wrote and which you reviewed or changed._
- **`FilteredGshareBP` (`0002`).** Claude wrote the C++ predictor, the Python SimObject
  class, `apply.py` and the standalone unit tests, from the design in `docs/PROPOSAL.md`
  (Chang et al.-style bias filter, storage-matched against gshare).
- **Scripts.** Claude added the `fgshare` option to `src/gem5/bp_se.py`, the `filter` and
  `hist` experiments to `scripts/run_matrix.py`, the storage and filter columns to
  `analysis/parse_stats.py`, and wrote `analysis/plot_*.py`.
- **RTL (`src/rtl/`).** Claude wrote the SystemVerilog predictor, the testbench, the golden-vector
  generator, the Python transcription used to check the RTL equations, and the Yosys and
  Cadence scripts. _TODO: what you checked or changed after running Icarus/Yosys/Genus._
- **Documents.** Claude drafted this README and this note.
- _TODO: earlier work (workloads, config, validation runs, NOTES.md): which parts did AI
  help with?_

## What was independently verified
- The filtered predictor with `filter_size=0` gives the same miss counts as a separate
  re-implementation of the ported gshare (unit test), and in gem5 the same mispredictions
  as `gshare-e2048` from `compare` (checked by `analysis/plot_filter.py`).
- Unit tests with injected wrong-path branches and squashes give the same committed
  misses as without them, so history repair is correct; the tests run under
  AddressSanitizer and UndefinedBehaviorSanitizer.
- Every gem5 run's checksum is compared with QEMU.
- Workload behaviour is checked against a predicted outcome before results are used;
  this caught two flawed workloads (`random` memorizable, `correlated` branch removed by
  gcc) and a size-unit bug (LocalBP takes bits, not counters). See `docs/NOTES.md`.
- _TODO: anything you re-derived by hand, read in the gem5 source, or rejected._

## What was rejected or changed
- _TODO: AI suggestions you did not use, and why._
