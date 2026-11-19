/* correlated: the third branch is the XOR of two earlier random branches.
 *
 * Branches B1 and B2 are random (unpredictable). B3 = B1 xor B2 is fully determined
 * by global history, so a global-history predictor (gshare, TAGE) can learn it and a
 * per-PC counter (bimodal) cannot. Expected: bimodal ~50% on B3, gshare/TAGE ~100%.
 *
 * Usage: correlated [iters]
 */
#include "bench.h"

int main(int argc, char **argv) {
    bench_args(&argc, &argv);
    long n = arg_size(argc, argv, 400000);
    uint8_t *x = malloc(n), *y = malloc(n);
    rng_seed(7);
    for (long i = 0; i < n; i++) { uint64_t r = rng_next(); x[i] = r & 1; y[i] = (r >> 1) & 1; }

    roi_begin();
    uint64_t acc = 0;
    for (long i = 0; i < n; i++) {
        int b1 = x[i], b2 = y[i];
        if (b1) { acc += 3; __asm__ volatile("" ::: "memory"); }
        if (b2) { acc ^= 5; __asm__ volatile("" ::: "memory"); }
        /* Hide b1/b2 from the optimizer. Without this, gcc threads the jumps: on each
         * path it already knows b1 and b2, so it removes the third branch, and
         * bimodal then matches TAGE (seen in the first compare run). */
        int b3 = b1 ^ b2;
        __asm__ volatile("" : "+r"(b3));
        if (b3) { acc += 7; __asm__ volatile("" ::: "memory"); }
    }
    roi_end();

    sink = acc;
    REPORT("correlated", acc);
    return 0;
}
