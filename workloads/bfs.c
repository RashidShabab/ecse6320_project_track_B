/* bfs: breadth-first search on a random sparse graph (CSR format).
 *
 * The "already visited?" branch is irregular and depends on graph structure, a common
 * pattern in graph analytics. It also misses in the cache, so it mixes branch and
 * memory effects.
 *
 * Usage: bfs [vertices] [avg_degree]
 */
#include "bench.h"

int main(int argc, char **argv) {
    bench_args(&argc, &argv);
    long nv = argc > 1 ? strtol(argv[1], NULL, 0) : 20000;
    long deg = argc > 2 ? strtol(argv[2], NULL, 0) : 8;
    long ne = nv * deg;
    long *off = malloc((nv + 1) * sizeof(long));
    int32_t *adj = malloc(ne * sizeof(int32_t));
    int32_t *dist = malloc(nv * sizeof(int32_t));
    int32_t *q = malloc(nv * sizeof(int32_t));
    rng_seed(5);
    for (long v = 0; v <= nv; v++) off[v] = v * deg;
    for (long e = 0; e < ne; e++) adj[e] = rng_next() % nv;
    for (long v = 0; v < nv; v++) dist[v] = -1;

    roi_begin();
    long head = 0, tail = 0;
    dist[0] = 0; q[tail++] = 0;
    while (head < tail) {
        int32_t u = q[head++];
        for (long e = off[u]; e < off[u + 1]; e++) {
            int32_t w = adj[e];
            if (dist[w] < 0) { dist[w] = dist[u] + 1; q[tail++] = w; }
        }
    }
    roi_end();

    uint64_t s = 0;
    for (long v = 0; v < nv; v++) s += (uint64_t)(dist[v] + 1);
    sink = s;
    REPORT("bfs", s);
    return 0;
}
