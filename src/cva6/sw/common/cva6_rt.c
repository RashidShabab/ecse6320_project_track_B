/* Bare-metal runtime for the workloads on the CVA6 Verilator model.
 *
 * Startup is riscv-tests' crt.S (machine mode, FPU on, one stack per hart), which jumps
 * to _init. Everything else comes from newlib; this file supplies the few system calls
 * newlib needs, over HTIF (tohost/fromhost, served by the testbench's fesvr):
 *   _write -> HTIF SYS_write, _sbrk -> bump heap after the stacks, _exit -> tohost.
 *
 * roi_begin()/roi_end() replace gem5's m5ops: they program the CVA6 hardware performance
 * counters, zero them, and print them at the end of the region of interest.
 */
#include <stdint.h>
#include <stddef.h>
#include <errno.h>
#include <stdio.h>
#include <sys/stat.h>

extern volatile uint64_t tohost, fromhost;
extern char _end[];
int main(int argc, char **argv);

static uint64_t htif_syscall(uint64_t which, uint64_t a0, uint64_t a1, uint64_t a2) {
    volatile uint64_t magic[8] __attribute__((aligned(64)));
    magic[0] = which; magic[1] = a0; magic[2] = a1; magic[3] = a2;
    __sync_synchronize();
    tohost = (uintptr_t)magic;
    while (fromhost == 0) ;
    fromhost = 0;
    __sync_synchronize();
    return magic[0];
}

void __attribute__((noreturn)) _exit(int code) {
    tohost = ((uint64_t)code << 1) | 1;
    for (;;) ;
}

int _write(int fd, const void *buf, size_t n) { return (int)htif_syscall(64, fd, (uintptr_t)buf, n); }
int _read(int fd, void *buf, size_t n) { (void)fd; (void)buf; (void)n; return 0; }
int _close(int fd) { (void)fd; return -1; }
int _lseek(int fd, int off, int whence) { (void)fd; (void)off; (void)whence; return 0; }
int _isatty(int fd) { (void)fd; return 1; }
int _fstat(int fd, struct stat *st) { (void)fd; st->st_mode = S_IFCHR; return 0; }
int _kill(int pid, int sig) { (void)pid; (void)sig; errno = EINVAL; return -1; }
int _getpid(void) { return 1; }

/* Heap: from 1 MiB past _end (crt.S puts 128 KiB stacks there) up to 240 MiB into DRAM. */
#define HEAP_LIMIT (0x80000000ull + (240ull << 20))
void *_sbrk(ptrdiff_t incr) {
    static uintptr_t brk;
    if (!brk) brk = ((uintptr_t)_end + (1u << 20) + 4095) & ~(uintptr_t)4095;
    if (brk + incr > HEAP_LIMIT) { errno = ENOMEM; return (void *)-1; }
    uintptr_t old = brk;
    brk += incr;
    return (void *)old;
}

uintptr_t handle_trap(uintptr_t cause, uintptr_t epc, uintptr_t regs[32]) {
    (void)regs;
    printf("TRAP cause=%lu epc=0x%lx\n", (unsigned long)cause, (unsigned long)epc);
    fflush(stdout);
    _exit(1337);
}

void _init(int cid, int nc) {
    (void)nc;
    if (cid != 0) for (;;) ;
    char *argv[] = {"bench", 0};
    int ret = main(1, argv);
    fflush(stdout);
    _exit(ret);
}

/* ---------------------------------------------------------------- ROI counters
 * mhpmcounter3..8; events 0x17-0x1B were added to core/perf_counters.sv for this project. */
static const char *ev_name[6] = {"cond", "cond_mis", "filtered", "filter_mis", "desync", "all_mis"};

#define CSRW(n, v) __asm__ volatile("csrw " #n ", %0" ::"r"((uint64_t)(v)))
#define CSRR(n) ({ uint64_t _v; __asm__ volatile("csrr %0, " #n : "=r"(_v)); _v; })

void roi_begin(void) {
    CSRW(mhpmevent3, 0x17); CSRW(mhpmevent4, 0x18); CSRW(mhpmevent5, 0x19);
    CSRW(mhpmevent6, 0x1A); CSRW(mhpmevent7, 0x1B); CSRW(mhpmevent8, 0x0A);
    CSRW(mhpmcounter3, 0); CSRW(mhpmcounter4, 0); CSRW(mhpmcounter5, 0);
    CSRW(mhpmcounter6, 0); CSRW(mhpmcounter7, 0); CSRW(mhpmcounter8, 0);
    CSRW(minstret, 0);
    CSRW(mcycle, 0);
}

void roi_end(void) {
    uint64_t cyc = CSRR(mcycle), ins = CSRR(minstret);
    uint64_t c[6] = {CSRR(mhpmcounter3), CSRR(mhpmcounter4), CSRR(mhpmcounter5),
                     CSRR(mhpmcounter6), CSRR(mhpmcounter7), CSRR(mhpmcounter8)};
    printf("ROI cycles=%llu instret=%llu", (unsigned long long)cyc, (unsigned long long)ins);
    for (int i = 0; i < 6; i++) printf(" %s=%llu", ev_name[i], (unsigned long long)c[i]);
    printf("\n");
}

/* The toolchain's libgcc is built for -mcmodel=medlow; its __clzdi2 reads a table with an
 * absolute 32-bit address, which cannot reach DRAM at 0x80000000. Use our own. */
int __clzdi2(unsigned long x) {
    int n = 0;
    if (!x) return 64;
    while (!(x & (1ul << 63))) { x <<= 1; n++; }
    return n;
}
