/*
 * Copyright (c) 2026 Rashid Shabab
 * All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without
 * modification, are permitted provided that the following conditions are
 * met: redistributions of source code must retain the above copyright
 * notice, this list of conditions and the following disclaimer;
 * redistributions in binary form must reproduce the above copyright
 * notice, this list of conditions and the following disclaimer in the
 * documentation and/or other materials provided with the distribution;
 * neither the name of the copyright holders nor the names of its
 * contributors may be used to endorse or promote products derived from
 * this software without specific prior written permission.
 *
 * THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
 * "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
 * LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
 * A PARTICULAR PURPOSE ARE DISCLAIMED.
 */

#include "cpu/pred/filtered_gshare.hh"

#include "base/bitfield.hh"
#include "base/intmath.hh"
#include "base/logging.hh"

namespace gem5
{

namespace branch_prediction
{

FilteredGshareBP::FilteredGshareBP(const FilteredGshareBPParams &params)
    : ConditionalPredictor(params),
      gshareSize(params.global_predictor_size),
      ctrBits(params.global_counter_bits),
      historyBits(params.global_history_bits
                      ? params.global_history_bits
                      : ceilLog2(params.global_predictor_size)),
      filterSize(params.filter_size),
      filterConfBits(params.filter_conf_bits),
      filteredInHistory(params.filtered_in_history),
      globalHistoryReg(params.numThreads, 0),
      gshareCtrs(gshareSize, SatCounter8(ctrBits)),
      filterDir(filterSize, false),
      filterConf(filterSize, SatCounter8(filterConfBits)),
      stats(this)
{
    if (!isPowerOf2(gshareSize))
        fatal("FilteredGshareBP: global_predictor_size must be a power of 2.\n");
    if (filterSize && !isPowerOf2(filterSize))
        fatal("FilteredGshareBP: filter_size must be 0 or a power of 2.\n");
    if (historyBits > 32)
        fatal("FilteredGshareBP: global history is limited to 32 bits.\n");
    if (filterConfBits < 1 || filterConfBits > 8)
        fatal("FilteredGshareBP: filter_conf_bits must be in 1..8.\n");

    historyMask = mask(historyBits);
    gshareMask = gshareSize - 1;
    filterMask = filterSize ? filterSize - 1 : 0;
    takenThreshold = (1ULL << (ctrBits - 1)) - 1;
}

/* Same index function as the ported GshareBP: PC XOR history, with history
 * longer than log2(table size) XOR-folded into the index. */
unsigned
FilteredGshareBP::gshareIndex(Addr pc, unsigned hist) const
{
    const unsigned idx_bits = ceilLog2(gshareSize);
    unsigned folded = 0;
    if (idx_bits) {
        for (unsigned h = hist; h; h >>= idx_bits)
            folded ^= h & gshareMask;
    }
    return ((pc >> instShiftAmt) ^ folded) & gshareMask;
}

unsigned
FilteredGshareBP::filterIndex(Addr pc) const
{
    return (pc >> instShiftAmt) & filterMask;
}

bool
FilteredGshareBP::entersHistory(const BPHistory *h) const
{
    return filteredInHistory || h->uncond || !h->filtered;
}

void
FilteredGshareBP::shiftHistory(ThreadID tid, bool taken)
{
    globalHistoryReg[tid] =
        ((globalHistoryReg[tid] << 1) | (taken ? 1 : 0)) & historyMask;
}

void
FilteredGshareBP::uncondBranch(ThreadID tid, Addr pc, void *&bp_history)
{
    BPHistory *h = new BPHistory;
    h->globalHistoryReg = globalHistoryReg[tid];
    h->gshareIdx = 0;
    h->filterIdx = 0;
    h->uncond = true;
    h->filtered = false;
    h->finalPred = true;
    bp_history = static_cast<void *>(h);
}

void
FilteredGshareBP::branchPlaceholder(ThreadID tid, Addr pc, bool uncond,
                                    void *&bp_history)
{
    // Only create a history object; do not touch predictor state.
    uncondBranch(tid, pc, bp_history);
}

Prediction
FilteredGshareBP::lookup(ThreadID tid, Addr pc, void *&bp_history)
{
    BPHistory *h = new BPHistory;
    h->globalHistoryReg = globalHistoryReg[tid];
    h->gshareIdx = gshareIndex(pc, globalHistoryReg[tid]);
    h->filterIdx = filterIndex(pc);
    h->uncond = false;
    h->filtered = filterSize && filterConf[h->filterIdx].isSaturated();
    h->finalPred = h->filtered
        ? static_cast<bool>(filterDir[h->filterIdx])
        : (gshareCtrs[h->gshareIdx] > takenThreshold);
    bp_history = static_cast<void *>(h);

    ++stats.lookups;
    if (h->filtered)
        ++stats.filteredLookups;

    return predictWithDefaultLatency(h->finalPred);
}

void
FilteredGshareBP::updateHistories(ThreadID tid, Addr pc, bool uncond,
                                  bool taken, Addr target,
                                  const StaticInstPtr &inst,
                                  void *&bp_history)
{
    assert(uncond || bp_history);
    if (uncond && !bp_history) {
        uncondBranch(tid, pc, bp_history);
    }
    if (entersHistory(static_cast<BPHistory *>(bp_history))) {
        shiftHistory(tid, taken);
    }
}

void
FilteredGshareBP::squash(ThreadID tid, void *&bp_history)
{
    BPHistory *h = static_cast<BPHistory *>(bp_history);
    globalHistoryReg[tid] = h->globalHistoryReg;
    delete h;
    bp_history = nullptr;
}

void
FilteredGshareBP::update(ThreadID tid, Addr pc, bool taken,
                         void *&bp_history, bool squashed,
                         const StaticInstPtr &inst, Addr target)
{
    assert(bp_history);
    BPHistory *h = static_cast<BPHistory *>(bp_history);

    // Misprediction: repair the speculative history with the real outcome.
    // Tables are trained only at commit.
    if (squashed) {
        globalHistoryReg[tid] = h->globalHistoryReg;
        if (entersHistory(h)) {
            shiftHistory(tid, taken);
        }
        return;
    }

    if (!h->uncond) {
        ++stats.committed;
        const bool wrong = h->finalPred != taken;

        if (h->filtered) {
            ++stats.committedFiltered;
            if (wrong)
                ++stats.filteredMispred;
        } else if (wrong) {
            ++stats.gshareMispred;
        }

        // gshare learns the branches the filter does not handle, plus the
        // filter's mistakes (the branch is no longer behaving as biased).
        if (!h->filtered || wrong) {
            if (taken)
                gshareCtrs[h->gshareIdx]++;
            else
                gshareCtrs[h->gshareIdx]--;
            ++stats.gshareUpdates;
        }

        // Filter: count consecutive repeats of the last outcome.
        if (filterSize) {
            if (filterDir[h->filterIdx] == taken) {
                filterConf[h->filterIdx]++;
            } else {
                filterDir[h->filterIdx] = taken;
                filterConf[h->filterIdx].reset();
            }
        }
    }

    delete h;
    bp_history = nullptr;
}

FilteredGshareBP::FilterStats::FilterStats(statistics::Group *parent)
    : statistics::Group(parent, "filter"),
      ADD_STAT(lookups, statistics::units::Count::get(),
               "Conditional lookups, including wrong-path lookups"),
      ADD_STAT(filteredLookups, statistics::units::Count::get(),
               "Lookups predicted by the bias filter"),
      ADD_STAT(committed, statistics::units::Count::get(),
               "Committed conditional branches"),
      ADD_STAT(committedFiltered, statistics::units::Count::get(),
               "Committed conditional branches predicted by the filter"),
      ADD_STAT(filteredMispred, statistics::units::Count::get(),
               "Committed filter predictions that were wrong"),
      ADD_STAT(gshareMispred, statistics::units::Count::get(),
               "Committed gshare predictions that were wrong"),
      ADD_STAT(gshareUpdates, statistics::units::Count::get(),
               "Counter updates written to the gshare table")
{
}

} // namespace branch_prediction
} // namespace gem5
