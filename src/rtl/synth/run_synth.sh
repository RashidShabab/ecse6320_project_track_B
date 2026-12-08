#!/usr/bin/env bash
# Yosys synthesis of every configuration in configs.txt (except edge2), two flows:
#   generic : flop-array tables (RESET_TABLES=1), technology-independent gates;
#             reports cells, flip-flops, CMOS transistor estimate, logic depth (ltp)
#   xc7     : synth_xilinx for a 7-series FPGA, RAM-style tables (RESET_TABLES=0) so
#             the tables can map to LUTRAM; reports LUT / FF / LUTRAM / CARRY counts
# Usage: synth/run_synth.sh [config-name ...]      Needs: yosys (>= 0.10)
# Output: build/synth/<flow>-<cfg>.{log,json,ltp}, then build/synth_summary.csv
set -euo pipefail
cd "$(dirname "$0")/.."
O=build/synth; mkdir -p "$O"
SEL=("$@")
want() { [ ${#SEL[@]} -eq 0 ] && return 0; for c in "${SEL[@]}"; do [ "$c" = "$1" ] && return 0; done; return 1; }

while read -r name G F H C I; do
    case "$name" in ''|\#*|edge2) continue;; esac
    want "$name" || continue
    for flow in generic xc7; do
        R=1; TECH="-tech cmos"
        if [ "$flow" = xc7 ]; then R=0; TECH=""; fi
        case $flow in
            generic) S="synth -flatten -top filtered_gshare; abc -g AND,NAND,OR,NOR,XOR,XNOR,MUX; opt_clean";;
            xc7)     S="synth_xilinx -family xc7 -flatten -top filtered_gshare";;
        esac
        echo "== $flow $name"
        yosys -q -l "$O/$flow-$name.log" -p "
            read_verilog -sv src/filtered_gshare.sv
            chparam -set GSHARE_ENTRIES $G -set FILTER_ENTRIES $F -set HIST_BITS $H \
                -set CONF_BITS $C -set FILTERED_IN_HIST $I -set RESET_TABLES $R filtered_gshare
            $S
            tee -q -o $O/$flow-$name.json stat -json $TECH
            tee -q -o $O/$flow-$name.ltp ltp -noff
        "
    done
done < configs.txt
python3 synth/summarize.py
