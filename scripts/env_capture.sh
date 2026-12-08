#!/bin/sh
# Record the host, simulator and tool versions used for the experiments.
# Usage: sh scripts/env_capture.sh   -> env/system_info_<YYYYmmdd_HHMM>.txt
# GEM5_DIR (default ~/gem5) and CROSS (default: the Bootlin toolchain in $HOME) can be overridden.
# Run from a plain shell: scons and yosys are found in ~/gem5-venv and ~/yosys-venv if not on PATH.
cd "$(dirname "$0")/.."
GEM5_DIR=${GEM5_DIR:-$HOME/gem5}
CROSS=${CROSS:-$HOME/riscv64-lp64d--glibc--stable-2026.08-1/bin/riscv64-linux-}
tool() { command -v "$1" 2>/dev/null || echo "$2"; }
SCONS=$(tool scons "$HOME/gem5-venv/bin/scons")
YOSYS=$(tool yosys "$HOME/yosys-venv/bin/yosys")
mkdir -p env
OUT="env/system_info_$(date +%Y%m%d_%H%M).txt"
v() { "$@" 2>&1 | head -n 1; }
sec() { printf '\n== %s\n' "$1"; }
{
    echo "captured: $(date -Iseconds)"
    sec "project";  echo "commit: $(git rev-parse --short HEAD 2>/dev/null)$(git diff --quiet 2>/dev/null || echo ' (+ uncommitted changes)')"
    sec "host";     uname -srmo; grep -m1 PRETTY_NAME /etc/os-release
                    grep -qi microsoft /proc/version && echo "WSL2: yes"
    sec "cpu";      lscpu | grep -E '^(Model name|Socket|Core|Thread|CPU\(s\)|L1d|L1i|L2|L3)'
    sec "memory";   grep -E '^(MemTotal|SwapTotal)' /proc/meminfo
    sec "load";     uptime
    sec "gem5";     echo "dir: $GEM5_DIR"
                    git -C "$GEM5_DIR" log -3 --format='%h %s' 2>&1
                    echo "branch: $(git -C "$GEM5_DIR" branch --show-current 2>&1)"
                    ls -l --time-style=+%F_%T "$GEM5_DIR/build/RISCV/gem5.opt" 2>&1
    sec "toolchain"; v "${CROSS}gcc" --version; v qemu-riscv64 --version
                    v gcc --version; v g++ --version; v python3 --version
                    python3 -c 'import matplotlib; print("matplotlib", matplotlib.__version__)' 2>&1
                    echo "scons $("$SCONS" --version 2>&1 | sed -n "s/.*SCons: v\([0-9.]*[0-9]\).*/\1/p" | head -n 1)"
    sec "rtl tools"; v iverilog -V; v verilator --version; v "$YOSYS" -V
} > "$OUT"
echo "$OUT"
