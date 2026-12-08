/* ptrchase: a memory-bound control workload with almost perfectly predictable branches.
 *
 * It walks a random cyclic linked list much larger than the L2 cache, so its IPC is set
 * by memory latency, not branches. If a predictor change moves this IPC, the change is
 * not a branch effect - it is the control case for "is it really branch behavior?".
 *
 * Usage: ptrchase [nodes] [steps]
 */
#include "bench.h"

typedef struct node { struct node *next; uint64_t pad[7]; } node;   /* 64 B = one line */

int main(int argc, char **argv) {
    bench_args(&argc, &argv);
    long n = argc > 1 ? strtol(argv[1], NULL, 0) : (1 << 16);        /* 4 MiB */
    long steps = argc > 2 ? strtol(argv[2], NULL, 0) : 400000;
    node *a = malloc(n * sizeof(node));
    long *perm = malloc(n * sizeof(long));
    for (long i = 0; i < n; i++) perm[i] = i;
    rng_seed(3);
    for (long i = n - 1; i > 0; i--) { long j = rng_next() % (i + 1); long t = perm[i]; perm[i] = perm[j]; perm[j] = t; }
    for (long i = 0; i < n; i++) a[perm[i]].next = &a[perm[(i + 1) % n]];

    roi_begin();
    node *p = &a[perm[0]];
    for (long s = 0; s < steps; s++) p = p->next;
    roi_end();

    sink = (uint64_t)(p - a);
    REPORT("ptrchase", (uint64_t)(p - a));
    return 0;
}
