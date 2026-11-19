/* interp: a small bytecode interpreter driven by a switch statement.
 *
 * The dispatch is an indirect jump (jump table), so it exercises the BTB and the
 * indirect predictor. The program is a loop that does arithmetic and a data-dependent
 * conditional, so both conditional and indirect behavior show up.
 *
 * Usage: interp [outer_iters]
 */
#include "bench.h"

enum { OP_PUSH, OP_ADD, OP_MUL, OP_XOR, OP_DUP, OP_POP, OP_JNZ_ODD, OP_DEC, OP_HALT };

int main(int argc, char **argv) {
    bench_args(&argc, &argv);
    long outer = arg_size(argc, argv, 3000);
    /* Inner program: counts r down from 64, mixing the stack on each step. */
    static const int prog[] = {
        OP_PUSH, 3, OP_ADD, OP_DUP, OP_MUL, OP_PUSH, 0x5bd1, OP_XOR,
        OP_JNZ_ODD, 12, OP_PUSH, 1, OP_ADD, OP_POP, OP_DEC, OP_HALT,
    };
    uint64_t total = 0;

    roi_begin();
    for (long o = 0; o < outer; o++) {
        int64_t st[64]; int sp = 0; int64_t r = 64 + (o & 7);
        st[sp++] = o;
        int pc = 0;
        for (;;) {
            int op = prog[pc++];
            switch (op) {
            case OP_PUSH: st[sp++] = prog[pc++]; break;
            case OP_ADD:  sp--; st[sp - 1] += st[sp]; break;
            case OP_MUL:  sp--; st[sp - 1] = (st[sp - 1] * st[sp]) & 0xffffff; break;
            case OP_XOR:  sp--; st[sp - 1] ^= st[sp]; break;
            case OP_DUP:  st[sp] = st[sp - 1]; sp++; break;
            case OP_POP:  total += st[--sp]; if (sp == 0) st[sp++] = r; break;
            case OP_JNZ_ODD: { int t = prog[pc++]; if (st[sp - 1] & 1) pc = t; break; }
            case OP_DEC:  if (--r > 0) pc = 0; break;
            case OP_HALT: goto done;
            }
            if (sp >= 60) sp = 1;
        }
    done:
        total += st[0];
    }
    roi_end();

    sink = total;
    REPORT("interp", total);
    return 0;
}
