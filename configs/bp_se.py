"""Run one RISC-V workload on a gem5 O3 core with a chosen branch predictor.

Syscall-emulation (SE) mode, single core, private L1I/L1D + L2, DDR4.
Workloads built with -DGEM5 bracket their kernel with m5 reset_stats/dump_stats,
so the first stats dump in m5out/stats.txt is the region of interest.

Example:
  gem5.opt -d results/raw/tage/sort configs/bp_se.py \
      --bp tage --binary workloads/build/sort.gem5 -- 100000
"""

import argparse

import m5
from m5.objects import (
    BiModeBP,
    BranchPredictor,
    GshareBP,
    LocalBP,
    LTAGE,
    MultiperspectivePerceptron8KB,
    TAGE,
    TAGE_SC_L_8KB,
    TAGE_SC_L_64KB,
    TournamentBP,
)

from gem5.components.boards.simple_board import SimpleBoard
from gem5.components.cachehierarchies.classic.private_l1_private_l2_cache_hierarchy import (
    PrivateL1PrivateL2CacheHierarchy,
)
from gem5.components.memory import DualChannelDDR4_2400
from gem5.components.processors.cpu_types import CPUTypes
from gem5.components.processors.simple_processor import SimpleProcessor
from gem5.isas import ISA
from gem5.resources.resource import BinaryResource
from gem5.simulate.simulator import Simulator


def make_conditional(name: str, entries: int, hist: int = 0):
    """Return a conditional predictor. `entries` scales the table-based ones
    (number of 2-bit counters in the main table); TAGE variants use their
    published fixed budgets."""
    if name == "bimodal":
        # gem5's LocalBP takes its size in BITS (it divides by localCtrBits),
        # unlike tournament/bi-mode, which take counters. Convert so that
        # --entries always means "number of 2-bit counters".
        return LocalBP(localPredictorSize=entries * 2, localCtrBits=2)
    if name == "tournament":
        return TournamentBP(
            localPredictorSize=entries,
            localHistoryTableSize=entries,
            globalPredictorSize=entries * 4,
            choicePredictorSize=entries * 4,
        )
    if name == "bimode":
        return BiModeBP(globalPredictorSize=entries * 4, choicePredictorSize=entries * 4)
    if name == "gshare":
        # Ported to ConditionalPredictor on gem5 branch bp-project
        # (gem5-patches/0001-gshare-port.patch). hist=0 -> log2(entries).
        return GshareBP(global_predictor_size=entries, global_history_bits=hist)
    if name == "tage":
        return TAGE()
    if name == "ltage":
        return LTAGE()
    if name == "tagescl8":
        return TAGE_SC_L_8KB()
    if name == "tagescl64":
        return TAGE_SC_L_64KB()
    if name == "mpp8":
        return MultiperspectivePerceptron8KB()
    raise ValueError(f"unknown predictor {name}")


parser = argparse.ArgumentParser()
parser.add_argument("--bp", default="tournament")
parser.add_argument("--entries", type=int, default=2048,
                    help="2-bit counters in the main table (bimodal/gshare: the whole "
                         "table; tournament/bimode: local table, global and "
                         "choice tables are 4x)")
parser.add_argument("--hist", type=int, default=0,
                    help="gshare global-history bits (0 = log2(entries))")
parser.add_argument("--binary", required=True)
parser.add_argument("--rob", type=int, default=192, help="ROB entries")
parser.add_argument("--extra-frontend-delay", type=int, default=0,
                    help="extra decode->rename cycles: deepens the pipeline, "
                         "raising the misprediction penalty")
parser.add_argument("--clk", default="3GHz")
parser.add_argument("args", nargs="*", help="workload arguments (after --)")
opts = parser.parse_args()

processor = SimpleProcessor(cpu_type=CPUTypes.O3, isa=ISA.RISCV, num_cores=1, clk_freq=opts.clk)
cpu = processor.cores[0].core
cpu.branchPred = BranchPredictor(
    conditionalBranchPred=make_conditional(opts.bp, opts.entries, opts.hist),
    # rv64gc has 2-byte compressed instructions, so only bit 0 of the PC is always 0.
    instShiftAmt=1,
)
cpu.numROBEntries = opts.rob
cpu.decodeToRenameDelay = 1 + opts.extra_frontend_delay

board = SimpleBoard(
    clk_freq=opts.clk,
    processor=processor,
    memory=DualChannelDDR4_2400(size="2GiB"),
    cache_hierarchy=PrivateL1PrivateL2CacheHierarchy(
        l1d_size="32KiB", l1i_size="32KiB", l2_size="512KiB"
    ),
)
board.set_se_binary_workload(BinaryResource(opts.binary), arguments=opts.args)

Simulator(board=board).run()
print(f"Exited at tick {m5.curTick()}")
