#!/usr/bin/env python3
"""Add FilteredGshareBP to a gem5 tree that already has 0001-gshare-port.patch.

Usage (from the project root, on the gem5 bp-project branch):
  python3 src/gem5/patches/0002-filtered-gshare/apply.py ~/gem5
  cd ~/gem5 && scons build/RISCV/gem5.opt -j16
  git add -A src/cpu/pred && git commit -m "cpu/pred: add FilteredGshareBP"
  git format-patch -1 -o <project>/src/gem5/patches/   # -> 0001-...; rename to 0002-...

It copies filtered_gshare.{hh,cc} into src/cpu/pred/, registers the SimObject
and source file in src/cpu/pred/SConscript, and appends the Python class to
src/cpu/pred/BranchPredictor.py. Running it twice is harmless.
"""
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

PY_CLASS = '''

class FilteredGshareBP(ConditionalPredictor):
    """gshare with a per-PC bias filter in front (gem5-patches/0002)."""

    type = "FilteredGshareBP"
    cxx_class = "gem5::branch_prediction::FilteredGshareBP"
    cxx_header = "cpu/pred/filtered_gshare.hh"

    global_predictor_size = Param.Unsigned(1024, "gshare table entries")
    global_counter_bits = Param.Unsigned(2, "Bits per gshare counter")
    global_history_bits = Param.Unsigned(
        0, "Global history length in bits; 0 = log2(global_predictor_size)"
    )
    filter_size = Param.Unsigned(
        512, "Bias-filter entries (power of 2); 0 disables the filter"
    )
    filter_conf_bits = Param.Unsigned(
        3,
        "Run-length confidence bits per filter entry; a branch is filtered "
        "after 2^bits - 1 repeats of the same outcome",
    )
    filtered_in_history = Param.Bool(
        True, "Shift filtered (biased) branches into the global history"
    )
'''


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    pred = Path(sys.argv[1]).expanduser() / "src" / "cpu" / "pred"
    if not (pred / "gshare.cc").exists():
        sys.exit(f"{pred} does not look like gem5's src/cpu/pred")

    for f in ("filtered_gshare.hh", "filtered_gshare.cc"):
        shutil.copy(HERE / "src" / "cpu" / "pred" / f, pred / f)
        print(f"copied {f}")

    sc = pred / "SConscript"
    text = sc.read_text()
    if "FilteredGshareBP" not in text:
        # works whether or not 'GshareBP' is followed by a comma
        new, n = re.subn(r"(['\"])GshareBP\1", r"\1GshareBP\1, \1FilteredGshareBP\1",
                         text, count=1)
        if n != 1:
            sys.exit("SConscript: could not find 'GshareBP' in sim_objects; add "
                     "'FilteredGshareBP' by hand")
        new, n = re.subn(r"Source\((['\"])gshare\.cc\1\)",
                         r"\g<0>\nSource(\1filtered_gshare.cc\1)", new, count=1)
        if n != 1:
            sys.exit("SConscript: could not find Source('gshare.cc'); add "
                     "Source('filtered_gshare.cc') by hand")
        sc.write_text(new)
        print("patched SConscript")

    bp = pred / "BranchPredictor.py"
    text = bp.read_text()
    if "class FilteredGshareBP" not in text:
        bp.write_text(text.rstrip("\n") + "\n" + PY_CLASS)
        print("patched BranchPredictor.py")


if __name__ == "__main__":
    main()
