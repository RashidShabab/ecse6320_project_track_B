#!/bin/bash
# CVA6's own BHT and our predictor *as integrated in CVA6* (fgshare_bp: 32-entry in-flight
# branch queue + fgshare_core), mapped onto ASAP7 like yosys_asap7.sh does for the bare core.
#
#   ./synth_cva6_bp.sh                 # bht + 9 fgshare_bp configurations
#   ./synth_cva6_bp.sh bht bp_g1024    # only these
#
# Needs: sv2v (CVA6's packages and type parameters are beyond Yosys's SystemVerilog),
# yosys (or yowasp-yosys), CVA6_BP = the patched CVA6 checkout (for bht.sv and the
# packages), ASAP7_ROOT as for yosys_asap7.sh. Results: build/yosys/<name>/ like the
# other flow, so yosys_summary.py and sta.py read them the same way.
set -u
cd "$(dirname "$0")"
: "${ASAP7_ROOT:?set ASAP7_ROOT to the asap7sc7p5t_28 checkout}"
: "${CVA6_BP:?set CVA6_BP to the patched CVA6 checkout}"
SV2V=${SV2V:-sv2v}
YOSYS=${YOSYS:-$(command -v yosys || command -v yowasp-yosys)}
PERIOD_PS=${PERIOD_PS:-500}
LIBS=$(ls "$ASAP7_ROOT"/LIB/NLDM/*_RVT_TT_*.lib)
SEQ=$(ls "$ASAP7_ROOT"/LIB/NLDM/*_SEQ_RVT_TT_*.lib)
LIBARGS=$(for l in $LIBS; do printf -- '-liberty %s ' "$l"; done)
I=$CVA6_BP/core/include
PKGS="$I/config_pkg.sv $I/cv64a6_imafdc_sv39_config_pkg.sv $I/build_config_pkg.sv $I/riscv_pkg.sv $I/ariane_pkg.sv"
SVFLAGS="-DSYNTHESIS -I$I -I$CVA6_BP/vendor/pulp-platform/common_cells/include"

# name      G_LOG F_LOG FEN HIST INH   (bp_<name> = fgshare_bp with these sizes)
CFGS="
bht
bp_g256      8  0  0  8  1
bp_fg256     7  6  1  8  1
bp_fgnh256   7  6  1  8  0
bp_g1024    10  0  0 10  1
bp_fg1024    9  8  1 10  1
bp_fgnh1024  9  8  1 10  0
bp_g4096    12  0  0 12  1
bp_fg4096   11 10  1 12  1
bp_fgnh4096 11 10  1 12  0
"
want() { [ $# -eq 1 ] && return 0; for w in "${@:2}"; do [ "$w" = "$1" ] && return 0; done; return 1; }

synth() {   # $1 = name, $2 = top, $3 = converted Verilog
    local O=build/yosys/$1 t0=$(date +%s)
    "$YOSYS" -q -l "$O/log" -p "
        read_verilog $3
        synth -top $2 -flatten
        dfflibmap -liberty $SEQ -dont_use DFF*Qx4*
        abc -D $PERIOD_PS $LIBARGS
        opt_clean -purge
        tee -o $O/stat.txt stat $LIBARGS
        write_verilog -noattr $O/netlist.v
        write_json $O/netlist.json
    " && echo "   ok in $(( $(date +%s) - t0 )) s" || echo "   FAILED: $O/log"
}

echo "$CFGS" | while read -r name glog flog fen hist inh; do
    [ -z "$name" ] && continue
    want "$name" "$@" || continue
    O=build/yosys/$name; mkdir -p "$O"
    echo "== $name"
    if [ "$name" = bht ]; then
        "$SV2V" $SVFLAGS $PKGS "$CVA6_BP/core/frontend/bht.sv" cva6_wrap/bht_top.sv \
            --top bht_top > "$O/design.v" || { echo "   sv2v FAILED"; continue; }
        synth "$name" bht_top "$O/design.v"
        continue
    fi
    # fixed-size copy: the plusarg configuration registers become constants
    sed -e "s/logic \[4:0\] *cfg_glog = 5'd10, cfg_flog = 5'd8;/wire [4:0] cfg_glog = 5'd$glog; wire [4:0] cfg_flog = 5'd$flog;/" \
        -e "s/logic \[5:0\] *cfg_hist = 6'd10;/wire [5:0] cfg_hist = 6'd$hist;/" \
        -e "s/logic  *cfg_fen = 1'b0, cfg_inhist = 1'b1, cfg_use = 1'b1;/wire cfg_fen = 1'b$fen; wire cfg_inhist = 1'b$inh; wire cfg_use = 1'b1;/" \
        -e "s/logic \[CONF_W-1:0\] cfg_conf_max = CONF_W'(7);/wire [CONF_W-1:0] cfg_conf_max = CONF_W'(7);/" \
        ../rtl/fgshare_bp.sv > "$O/fgshare_bp_fixed.sv"
    [ "$(grep -c '^ *wire .*cfg_' "$O/fgshare_bp_fixed.sv")" = 4 ] || { echo "   config rewrite FAILED"; continue; }
    sed -e "s/parameter int G_LOG = 10/parameter int G_LOG = $glog/" \
        -e "s/parameter int F_LOG = 0/parameter int F_LOG = $flog/" \
        -e "s/parameter int HIST  = 10/parameter int HIST  = $hist/" \
        cva6_wrap/fgbp_top.sv > "$O/fgbp_top.sv"
    "$SV2V" $SVFLAGS $PKGS ../rtl/fgshare_core.sv "$O/fgshare_bp_fixed.sv" "$O/fgbp_top.sv" \
        --top fgbp_top > "$O/design.v" \
        || { echo "   sv2v FAILED"; continue; }
    synth "$name" fgbp_top "$O/design.v"
done
