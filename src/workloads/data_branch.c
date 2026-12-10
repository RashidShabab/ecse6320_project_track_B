/* data_branch: one data-dependent branch, "if (a[i] >= 128)".
 *
 * mode 0 (sorted)   - the branch flips once; every predictor should be near-perfect.
 * mode 1 (random)   - outcome is a coin flip; no history-based predictor can beat ~50%.
 *                     This is the intended "the modification does not help" case.
 * mode 2 (biased)   - 90% taken at random; a 2-bit counter gets ~90%, history adds little.
 *
 * The defaults make ONE pass over 256 K elements (256 KiB, fits in L2). The first
 * version made 20 passes over 32 K elements, and large TAGE predictors memorized the
 * repeated "random" sequence (TAGE-SC-L 64KB: 53 MPKI vs 78 for bimodal).
 *
 * Usage: data_branch <mode> [n] [reps]
 */
#include "bench.h"

static int cmp_u8(const void *a, const void *b) {
    return *(const uint8_t *)a - *(const uint8_t *)b;
}

int main(int argc, char **argv) {
    bench_args(&argc, &argv);
    int mode = argc > 1 ? atoi(argv[1]) : 1;
    long n = argc > 2 ? strtol(argv[2], NULL, 0) : 262144;
    long reps = argc > 3 ? strtol(argv[3], NULL, 0) : 1;
    uint8_t *a = malloc(n);
    rng_seed(42);
    for (long i = 0; i < n; i++) {
        uint64_t r = rng_next();
        if (mode == 2) a[i] = (r % 100) < 90 ? 200 : 50;
        else a[i] = (uint8_t)(r >> 32);
    }
#ifdef SETUP_COUNTING_SORT
    /* CVA6 build of `sorted` only (src/cva6/sw/Makefile): the same sorted array as
     * qsort, in two passes. qsort's ~100-200 M setup instructions took hours on the
     * cycle-accurate RTL model; the region of interest below is unchanged. */
    if (mode == 0) {
        long count[256] = {0};
        for (long i = 0; i < n; i++) count[a[i]]++;
        for (long v = 0, i = 0; v < 256; v++)
            for (long k = 0; k < count[v]; k++) a[i++] = (uint8_t)v;
    }
    (void)cmp_u8;
#else
    if (mode == 0) qsort(a, n, 1, cmp_u8);
#endif

    roi_begin();
    uint64_t sum = 0;
    for (long r = 0; r < reps; r++)
        for (long i = 0; i < n; i++) {
            /* Barrier stops gcc from turning the branch into a branchless select. */
            if (a[i] >= 128) { sum += a[i]; __asm__ volatile("" ::: "memory"); }
        }
    roi_end();

    sink = sum;
    REPORT(mode == 0 ? "data_branch_sorted" : mode == 1 ? "data_branch_random" : "data_branch_biased", sum);
    return 0;
}
