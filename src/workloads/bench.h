/* Shared helpers for the branch-prediction workloads.
 *
 * Every workload:
 *   - takes an optional size argument (argv[1]); the default keeps a gem5 O3 run short
 *   - builds its input before the region of interest (ROI)
 *   - runs the kernel between roi_begin() and roi_end()
 *   - prints a checksum so results can be checked natively, on QEMU, and on gem5
 *
 * With -DGEM5, roi_begin/roi_end emit gem5 m5ops (reset_stats / dump_stats),
 * so the gem5 stats cover only the kernel, not input generation.
 */
#ifndef BENCH_H
#define BENCH_H

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#ifdef GEM5
/* RISC-V m5op encoding: opcode 0x7b, function in bits 31:25 (util/m5/src/abi/riscv).
 * Arguments go in a0/a1 and gem5 writes a result back into a0, so the argument setup
 * and the op must be one asm statement that declares a0/a1 clobbered. (Splitting them
 * let gcc keep a live value in a0 across the op, which gem5 then overwrote.) */
#define M5OP(func) \
    __asm__ volatile("li a0, 0\n\tli a1, 0\n\t.long %0" ::"i"(0x7b | ((func) << 25)) : "a0", "a1", "memory")
static inline void roi_begin(void) { M5OP(0x40); } /* reset_stats */
static inline void roi_end(void)   { M5OP(0x41); } /* dump_stats  */
#elif defined(CVA6)
/* CVA6 bare metal (src/cva6/sw): zero and read the hardware performance counters. */
void roi_begin(void);
void roi_end(void);
#else
static inline void roi_begin(void) {}
static inline void roi_end(void) {}
#endif

/* Deterministic xorshift64* generator, so every run sees the same input. */
static uint64_t rng_state = 0x9E3779B97F4A7C15ull;
static inline void rng_seed(uint64_t s) { rng_state = s ? s : 0x9E3779B97F4A7C15ull; }
static inline uint64_t rng_next(void) {
    uint64_t x = rng_state;
    x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    rng_state = x;
    return x * 0x2545F4914F6CDD1Dull;
}

/* gem5 v26 SE mode (RISC-V, glibc 2.43 static) hands the program corrupted argv
 * strings: the strings are written to the right stack addresses at load time but
 * read back as garbage. Workaround: gem5 builds take their arguments from a
 * compile-time string, BENCH_ARGS (e.g. -DBENCH_ARGS='"1 32768"'), and ignore the
 * real argv. Every gem5 run's checksum is compared against QEMU's for the same
 * arguments, which also catches any other memory corruption. */
static inline void bench_args(int *argc, char ***argv) {
#ifdef BENCH_ARGS
    static char buf[] = BENCH_ARGS;
    static char *fake[8] = {"bench"};
    int n = 1;
    for (char *p = buf; *p && n < 7;) {
        while (*p == ' ') *p++ = 0;
        if (!*p) break;
        fake[n++] = p;
        while (*p && *p != ' ') p++;
    }
    fake[n] = 0;
    *argc = n;
    *argv = fake;
#else
    (void)argc; (void)argv;
#endif
}

static inline long arg_size(int argc, char **argv, long dflt) {
    return argc > 1 ? strtol(argv[1], NULL, 0) : dflt;
}

/* Keeps the compiler from deleting a result. */
static volatile uint64_t sink;

#define REPORT(name, checksum) \
    printf("%s checksum=%llu\n", name, (unsigned long long)(checksum))

#endif
