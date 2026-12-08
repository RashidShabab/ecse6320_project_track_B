#!/usr/bin/env bash
# Run the same testbench in Cadence Xcelium (vectors made by ../run_sim.sh first).
# Usage (from src/rtl/): cadence/xcelium.sh fg512 512 256 10 3 1 mix
set -euo pipefail
name=$1 G=$2 F=$3 H=$4 C=$5 I=$6 trace=${7:-mix}
xrun -sv -top tb_filtered_gshare tb/tb_filtered_gshare.sv src/filtered_gshare.sv \
    -defparam tb_filtered_gshare.GSHARE_ENTRIES="$G" -defparam tb_filtered_gshare.FILTER_ENTRIES="$F" \
    -defparam tb_filtered_gshare.HIST_BITS="$H" -defparam tb_filtered_gshare.CONF_BITS="$C" \
    -defparam tb_filtered_gshare.FILTERED_IN_HIST="$I" \
    +vectors="build/vectors/$name-$trace.txt" -l "build/xrun-$name-$trace.log" | grep RESULT
