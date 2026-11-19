/* sort: insertion-sorted runs merged by a hand-written merge sort on random integers.
 *
 * A realistic kernel: comparisons are data-dependent and hard to predict, mixed with
 * easy loop branches. Hand-written (not libc qsort) so the branch code is the same
 * across toolchains.
 *
 * Usage: sort [n]
 */
#include "bench.h"
#include <string.h>

static void msort(uint32_t *a, uint32_t *tmp, long n) {
    if (n <= 16) {
        for (long i = 1; i < n; i++) {
            uint32_t v = a[i]; long j = i - 1;
            while (j >= 0 && a[j] > v) { a[j + 1] = a[j]; j--; }
            a[j + 1] = v;
        }
        return;
    }
    long h = n / 2;
    msort(a, tmp, h);
    msort(a + h, tmp, n - h);
    long i = 0, j = h, k = 0;
    while (i < h && j < n) tmp[k++] = (a[i] <= a[j]) ? a[i++] : a[j++];
    while (i < h) tmp[k++] = a[i++];
    while (j < n) tmp[k++] = a[j++];
    memcpy(a, tmp, n * sizeof *a);
}

int main(int argc, char **argv) {
    bench_args(&argc, &argv);
    long n = arg_size(argc, argv, 100000);
    uint32_t *a = malloc(n * sizeof *a), *tmp = malloc(n * sizeof *a);
    rng_seed(99);
    for (long i = 0; i < n; i++) a[i] = (uint32_t)rng_next();

    roi_begin();
    msort(a, tmp, n);
    roi_end();

    uint64_t h = 0;
    for (long i = 0; i < n; i++) { if (i && a[i - 1] > a[i]) { puts("sort FAILED"); return 1; } h = h * 31 + a[i]; }
    sink = h;
    REPORT("sort", h);
    return 0;
}
