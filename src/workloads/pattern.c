/* pattern: one branch that is taken P-1 times, then not taken once, repeating
 * (the shape of a loop-exit branch with trip count P).
 *
 * To predict the single not-taken outcome a predictor must see the whole run of P-1
 * taken outcomes, i.e. it needs at least P-1 bits of history. Sweeping P therefore
 * exposes each predictor's effective history length: short P is easy for everyone,
 * long P only for long-history predictors (TAGE) or a loop predictor.
 * (A RANDOM pattern of period P is NOT a good test: a window of only ~log2(P)+few
 * bits usually identifies the position, so it is learnable with short history.
 * The first version of this workload made that mistake; see docs/NOTES.md.)
 *
 * Usage: pattern <period> [iters]
 */
#include "bench.h"

int main(int argc, char **argv) {
    bench_args(&argc, &argv);
    int p = argc > 1 ? atoi(argv[1]) : 8;
    long n = argc > 2 ? strtol(argv[2], NULL, 0) : 1000000;
    if (p < 1 || p > 1024) p = 8;
    uint8_t pat[1024];
    for (int i = 0; i < p; i++) pat[i] = (i != p - 1);      /* T...T N */

    roi_begin();
    uint64_t acc = 0;
    int k = 0;
    for (long i = 0; i < n; i++) {
        if (pat[k]) { acc += i; __asm__ volatile("" ::: "memory"); }
        if (++k == p) k = 0;
    }
    roi_end();

    sink = acc;
    printf("pattern period=%d ", p);
    REPORT("pattern", acc);
    return 0;
}
