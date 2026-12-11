#!/bin/bash
# RTL-to-GDS for the predictor block on ASAP7 (Cadence Genus + Innovus).
#
#   ./run_pd.sh                  # all 9 configurations, synthesis + place & route
#   ./run_pd.sh syn              # synthesis only (minutes; do this first)
#   ./run_pd.sh all g1024 fg1024 # only the named configurations
#
# Environment: ASAP7_ROOT (required), PERIOD_PS (default 500 = 2 GHz), CORNER (TT),
# VT (RVT), UTIL (0.60), CPUS (8). Results: build/<cfg>/{syn,pnr}/; summary: collect.py.
# Matches the CVA6 sweep: gshare-N = N counters, history log2 N; fgshare-N = N/2 counters
# + N/4 filter entries (same storage), 3-bit confidence; -nh = filtered branches stay out
# of the history.
set -u
cd "$(dirname "$0")"
STEP=${1:-all}; shift || true
: "${ASAP7_ROOT:?set ASAP7_ROOT to the asap7sc7p5t_28 checkout}"
export PERIOD_PS=${PERIOD_PS:-500}

# name        G_LOG F_LOG FEN HIST INH
CFGS="
g256          8     0     0   8    1
fg256         7     6     1   8    1
fgnh256       7     6     1   8    0
g1024         10    0     0   10   1
fg1024        9     8     1   10   1
fgnh1024      9     8     1   10   0
g4096         12    0     0   12   1
fg4096        11    10    1   12   1
fgnh4096      11    10    1   12   0
"
want() { [ $# -eq 1 ] && return 0; for w in "${@:2}"; do [ "$w" = "$1" ] && return 0; done; return 1; }

echo "$CFGS" | while read -r name glog flog fen hist inh; do
    [ -z "$name" ] && continue
    want "$name" "$@" || continue
    export CFG=$name NPRED=2 G_LOG=$glog F_LOG=$flog FEN=$fen HIST=$hist CONF=3 INH=$inh
    mkdir -p build/$name
    # Genus/Innovus don't overwrite an existing log (they write genus.log1, ...), and the
    # PD-DONE checks below read genus.log/innovus.log: remove old logs first.
    rm -f build/$name/genus.log* build/$name/genus.cmd* build/$name/innovus.log* build/$name/innovus.cmd*
    echo "== $name: G_LOG=$glog F_LOG=$flog FEN=$fen HIST=$hist INH=$inh period=${PERIOD_PS}ps"
    genus -batch -no_gui -files genus.tcl -log build/$name/genus > /dev/null 2>&1
    grep -q "PD-DONE genus" build/$name/genus.log || { echo "   genus FAILED: build/$name/genus.log"; grep -E "PD-ERROR|Error" build/$name/genus.log | head -5; continue; }
    echo "   genus ok"
    [ "$STEP" = syn ] && continue
    innovus -batch -no_gui -files innovus.tcl -log build/$name/innovus.log > build/$name/innovus.stdout 2>&1
    # Innovus prints Tcl puts to stdout only (not to innovus.log): check the stdout copy.
    grep -q "PD-DONE innovus" build/$name/innovus.stdout || { echo "   innovus FAILED: build/$name/innovus.log"; grep -E "PD-ERROR|\*\*ERROR" build/$name/innovus.log | head -5; continue; }
    echo "   innovus ok: build/$name/pnr/fgshare_fixed.gds"
done
python3 collect.py
