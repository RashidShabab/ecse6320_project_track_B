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

/*
 * Filtered gshare: a gshare predictor with a small per-PC bias filter in
 * front of it (after Chang, Evers & Patt, "Improving branch prediction
 * accuracy by reducing pattern history table interference", PACT 1996).
 *
 * Filter entry = last outcome (1 bit) + run-length confidence counter
 * (filter_conf_bits). The counter counts consecutive repeats of the last
 * outcome and resets when the direction changes. A saturated entry marks the
 * branch as strongly biased:
 *   - the filter's direction is the prediction;
 *   - the gshare table is NOT trained (unless the filter was wrong), so biased
 *     branches stop occupying and aliasing with gshare entries;
 *   - optionally (filtered_in_history = False) the branch is also left out of
 *     the global history, so history bits are spent on non-trivial branches.
 *
 * Storage (bits) = global_predictor_size * global_counter_bits
 *                + filter_size * (1 + filter_conf_bits)
 *                + global_history_bits.
 * filter_size = 0 disables the filter; the predictor is then identical to the
 * ported GshareBP (used as a regression check).
 */

#ifndef __CPU_PRED_FILTERED_GSHARE_HH__
#define __CPU_PRED_FILTERED_GSHARE_HH__

#include <vector>

#include "base/sat_counter.hh"
#include "base/statistics.hh"
#include "cpu/pred/conditional.hh"
#include "params/FilteredGshareBP.hh"

namespace gem5
{

namespace branch_prediction
{

class FilteredGshareBP : public ConditionalPredictor
{
  public:
    FilteredGshareBP(const FilteredGshareBPParams &params);

    Prediction lookup(ThreadID tid, Addr pc, void *&bp_history) override;
    void branchPlaceholder(ThreadID tid, Addr pc, bool uncond,
                           void *&bp_history) override;
    void updateHistories(ThreadID tid, Addr pc, bool uncond, bool taken,
                         Addr target, const StaticInstPtr &inst,
                         void *&bp_history) override;
    void squash(ThreadID tid, void *&bp_history) override;
    void update(ThreadID tid, Addr pc, bool taken, void *&bp_history,
                bool squashed, const StaticInstPtr &inst,
                Addr target) override;

  private:
    struct BPHistory
    {
        /** Global history before this branch (restored on squash). */
        unsigned globalHistoryReg;
        unsigned gshareIdx;
        unsigned filterIdx;
        /** Unconditional branch: updates history only, never a table. */
        bool uncond;
        /** The prediction came from a confident filter entry. */
        bool filtered;
        bool finalPred;
    };

    unsigned gshareIndex(Addr pc, unsigned hist) const;
    unsigned filterIndex(Addr pc) const;
    /** True if this branch's outcome is shifted into the global history. */
    bool entersHistory(const BPHistory *h) const;
    void shiftHistory(ThreadID tid, bool taken);
    void uncondBranch(ThreadID tid, Addr pc, void *&bp_history);

    const unsigned gshareSize;
    const unsigned ctrBits;
    const unsigned historyBits;
    const unsigned filterSize;
    const unsigned filterConfBits;
    const bool filteredInHistory;

    unsigned historyMask;
    unsigned gshareMask;
    unsigned filterMask;
    unsigned takenThreshold;

    std::vector<unsigned> globalHistoryReg;
    std::vector<SatCounter8> gshareCtrs;
    std::vector<bool> filterDir;
    std::vector<SatCounter8> filterConf;

    struct FilterStats : public statistics::Group
    {
        FilterStats(statistics::Group *parent);
        /** Conditional lookups, including wrong-path ones. */
        statistics::Scalar lookups;
        statistics::Scalar filteredLookups;
        /** Committed conditional branches. */
        statistics::Scalar committed;
        /** Committed branches predicted by the filter. */
        statistics::Scalar committedFiltered;
        /** Committed filter predictions that were wrong. */
        statistics::Scalar filteredMispred;
        /** Committed gshare predictions that were wrong. */
        statistics::Scalar gshareMispred;
        /** Writes to the gshare counter table. */
        statistics::Scalar gshareUpdates;
    } stats;
};

} // namespace branch_prediction
} // namespace gem5

#endif // __CPU_PRED_FILTERED_GSHARE_HH__
