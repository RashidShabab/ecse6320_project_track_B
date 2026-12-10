#!/bin/bash
# Open-source cross-check of the Genus step: Yosys + ABC mapped onto the ASAP7 cells.
#
#   ./yosys_asap7.sh                 # all 9 configurations
#   ./yosys_asap7.sh g1024 fg1024    # only these
#
# Needs: yosys (or yowasp-yosys), ASAP7_ROOT with unpacked LIB/NLDM/*_RVT_TT_*.lib
# (the release ships .7z archives: `7za x` each one first). PERIOD_PS (default 500) is the
# ABC delay target. Results: build/yosys/<cfg>/{log,stat.txt,ltp.txt,netlist.v,netlist.json}.
# Gives ASAP7 cell area and logic depth (longest path in mapped cells, flip-flops cut).
# Timing: sta.py on netlist.json (ABC's own report is not visible through the YoWASP
# build of Yosys); yosys_summary.py runs it. No wires: Genus/Innovus give real timing.
set -u
cd "$(dirname "$0")"
: "${ASAP7_ROOT:?set ASAP7_ROOT to the asap7sc7p5t_28 checkout}"
YOSYS=${YOSYS:-$(command -v yosys || command -v yowasp-yosys)}
PERIOD_PS=${PERIOD_PS:-500}
LIBS=$(ls "$ASAP7_ROOT"/LIB/NLDM/*_RVT_TT_*.lib)
SEQ=$(ls "$ASAP7_ROOT"/LIB/NLDM/*_SEQ_RVT_TT_*.lib)
LIBARGS=$(for l in $LIBS; do printf -- '-liberty %s ' "$l"; done)

# name   G_LOG F_LOG FEN HIST INH   (same table as run_pd.sh)
CFGS="
g256      8  0  0  8  1
fg256     7  6  1  8  1
fgnh256   7  6  1  8  0
g1024    10  0  0 10  1
fg1024    9  8  1 10  1
fgnh1024  9  8  1 10  0
g4096    12  0  0 12  1
fg4096   11 10  1 12  1
fgnh4096 11 10  1 12  0
"
want() { [ $# -eq 1 ] && return 0; for w in "${@:2}"; do [ "$w" = "$1" ] && return 0; done; return 1; }
echo "$CFGS" | while read -r name glog flog fen hist inh; do
    [ -z "$name" ] && continue
    want "$name" "$@" || continue
    O=build/yosys/$name; mkdir -p "$O"
    echo "== $name"
    t0=$(date +%s)
    "$YOSYS" -q -l "$O/log" -p "
        read_verilog -sv ../rtl/fgshare_core.sv ../rtl/synth/fgshare_fixed.sv
        chparam -set NPRED 2 -set G_LOG $glog -set F_LOG $flog -set FEN $fen -set HIST $hist -set CONF 3 -set INH $inh fgshare_fixed
        synth -top fgshare_fixed -flatten
        dfflibmap -liberty $SEQ -dont_use DFF*Qx4*
        abc -D $PERIOD_PS $LIBARGS
        opt_clean -purge
        tee -o $O/stat.txt stat $LIBARGS
        $(for l in $LIBS; do printf 'read_liberty -lib -ignore_miss_func %s\n' "$l"; done)
        tee -o $O/ltp.txt ltp -noff
        write_verilog -noattr $O/netlist.v
        write_json $O/netlist.json
    " && echo "   ok in $(( $(date +%s) - t0 )) s" || echo "   FAILED: $O/log"
done
