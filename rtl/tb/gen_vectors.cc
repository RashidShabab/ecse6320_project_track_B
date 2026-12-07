// Golden test vectors for the RTL, produced by the C++ FilteredGshareBP that is built
// into gem5 (gem5-patches/0002-filtered-gshare), compiled against the stub gem5 headers
// used by its unit tests.
//
// Usage: gen_vectors G F H C INH trace n seed out.txt
//   G gshare entries, F filter entries (0 = plain gshare), H history bits,
//   C confidence bits, INH 1/0 = filtered branches enter the history,
//   trace = mix | loop | alias | rand, n = branches, seed = RNG seed.
// Output: one committed branch per line, "pc_hex uncond taken expected_prediction".
// The number of committed mispredictions is printed on stdout.
//
// Branches are processed in order, exactly as the testbench drives the RTL:
// lookup -> history update with the prediction -> (if wrong) squash-repair -> commit.

#include "cpu/pred/filtered_gshare.hh"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>

using namespace gem5;
using namespace gem5::branch_prediction;

struct Br { Addr pc; bool uncond; bool taken; };

static std::vector<Br>
makeTrace(const char *kind, long n, unsigned seed)
{
    std::mt19937_64 rng(seed);
    std::uniform_real_distribution<double> u(0.0, 1.0);
    std::vector<Br> t;
    const Addr base = 0x80001000;
    if (!std::strcmp(kind, "mix")) {
        // 40 static branches, 99 % biased, then b1, b2 random and b3 = b1 ^ b2,
        // a loop branch and an unconditional jump.
        for (long it = 0; (long)t.size() < n; it++) {
            for (int k = 0; k < 40; k++) {
                bool dir = k & 1;
                t.push_back({base + Addr(k) * 0x46, false, u(rng) < 0.99 ? dir : !dir});
            }
            bool b1 = u(rng) < 0.5, b2 = u(rng) < 0.5;
            t.push_back({base + 0x8000, false, b1});
            t.push_back({base + 0x8010, false, b2});
            t.push_back({base + 0x8020, false, bool(b1 ^ b2)});
            t.push_back({base + 0x8030, false, it % 64 != 63});
            t.push_back({base + 0x8040, true, true});
        }
    } else if (!std::strcmp(kind, "loop")) {
        // loop-exit pattern of period 8, plus the back-edge jump
        for (long it = 0; (long)t.size() < n; it++) {
            t.push_back({base + 0x200, false, it % 8 != 7});
            t.push_back({base + 0x220, true, true});
        }
    } else if (!std::strcmp(kind, "alias")) {
        // 600 static branches with mixed biases: heavy aliasing in small tables
        std::vector<double> p(600);
        const double biases[] = {0.5, 0.9, 0.99, 1.0, 0.0, 0.1};
        for (auto &x : p) x = biases[rng() % 6];
        while ((long)t.size() < n) {
            unsigned k = rng() % 600;
            t.push_back({base + Addr(k) * 6 + 0x10000 * (k % 3), (k % 37) == 0,
                         (k % 37) == 0 ? true : u(rng) < p[k]});
        }
    } else if (!std::strcmp(kind, "rand")) {
        while ((long)t.size() < n)
            t.push_back({base + 0x500, false, bool(rng() & 1)});
    } else {
        std::fprintf(stderr, "unknown trace %s\n", kind);
        std::exit(2);
    }
    t.resize(n);
    return t;
}

int
main(int argc, char **argv)
{
    if (argc != 10) {
        std::fprintf(stderr, "usage: gen_vectors G F H C INH trace n seed out\n");
        return 2;
    }
    FilteredGshareBPParams p;
    p.numThreads = 1;
    p.instShiftAmt = 1;
    p.global_predictor_size = std::atoi(argv[1]);
    p.filter_size = std::atoi(argv[2]);
    p.global_history_bits = std::atoi(argv[3]);
    p.filter_conf_bits = std::atoi(argv[4]);
    p.filtered_in_history = std::atoi(argv[5]) != 0;
    auto trace = makeTrace(argv[6], std::atol(argv[7]), std::atoi(argv[8]));

    FilteredGshareBP bp(p);
    StaticInstPtr si = nullptr;
    FILE *out = std::fopen(argv[9], "w");
    if (!out) { std::perror(argv[9]); return 1; }
    long miss = 0;
    for (const auto &b : trace) {
        void *h = nullptr;
        bool pred;
        if (b.uncond) {
            pred = true;
            bp.updateHistories(0, b.pc, true, true, 0, si, h);
        } else {
            pred = bp.lookup(0, b.pc, h).taken;
            bp.updateHistories(0, b.pc, false, pred, 0, si, h);
            if (pred != b.taken) {
                miss++;
                bp.update(0, b.pc, b.taken, h, true, si, 0);
            }
        }
        bp.update(0, b.pc, b.taken, h, false, si, 0);
        std::fprintf(out, "%016llx %d %d %d\n", (unsigned long long)b.pc, b.uncond,
                     b.taken, pred);
    }
    std::fclose(out);
    std::printf("%ld\n", miss);
    return 0;
}
