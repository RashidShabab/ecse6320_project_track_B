#!/usr/bin/env bash
# Build golden vectors from the C++ model and check the RTL against them in Icarus.
# Usage: ./run_sim.sh [config-name ...]     (default: every config in configs.txt)
# Needs: g++, iverilog (>= 11), vvp. Output: build/sim_results.txt
set -euo pipefail
cd "$(dirname "$0")"
B=build; mkdir -p "$B/vectors" "$B/sim"
P=../gem5-patches/0002-filtered-gshare
N=${N:-20000}
g++ -std=c++17 -O2 -I"$P/test/stub" -I"$P/src" tb/gen_vectors.cc \
    "$P/src/cpu/pred/filtered_gshare.cc" -o "$B/gen_vectors"

RES="$B/sim_results.txt"; : > "$RES"
fails=0
run() {  # name G F H C I reset
    local name=$1 G=$2 F=$3 H=$4 C=$5 I=$6 R=$7 tag=$1
    [ "$R" = 0 ] && tag="$name-ram"
    iverilog -g2012 -o "$B/sim/$tag" -s tb_filtered_gshare \
        -Ptb_filtered_gshare.GSHARE_ENTRIES="$G" -Ptb_filtered_gshare.FILTER_ENTRIES="$F" \
        -Ptb_filtered_gshare.HIST_BITS="$H" -Ptb_filtered_gshare.CONF_BITS="$C" \
        -Ptb_filtered_gshare.FILTERED_IN_HIST="$I" -Ptb_filtered_gshare.RESET_TABLES="$R" \
        tb/tb_filtered_gshare.sv src/filtered_gshare.sv
    for trace in mix loop alias rand; do
        local v="$B/vectors/$name-$trace.txt"
        local want; want=$("$B/gen_vectors" "$G" "$F" "$H" "$C" "$I" "$trace" "$N" 7 "$v")
        local line; line=$(vvp -n "$B/sim/$tag" +vectors="$v" | grep '^RESULT' || echo "RESULT FAIL no output")
        local got; got=$(echo "$line" | sed -n 's/.*mispredicts=\([0-9]*\).*/\1/p')
        local verdict=PASS
        if ! echo "$line" | grep -q PASS || [ "$got" != "$want" ]; then verdict=FAIL; fails=$((fails+1)); fi
        printf "%-6s %-14s %-6s model_mispredicts=%-6s %s\n" "$verdict" "$tag" "$trace" "$want" "$line" | tee -a "$RES"
    done
}
want_cfg() { [ $# -eq 0 ] && return 0; for c in "${SEL[@]}"; do [ "$c" = "$1" ] && return 0; done; return 1; }
SEL=("$@")
while read -r name G F H C I; do
    case "$name" in ''|\#*) continue;; esac
    if [ ${#SEL[@]} -eq 0 ] || want_cfg "$name"; then run "$name" "$G" "$F" "$H" "$C" "$I" 1; fi
done < configs.txt
# RAM-style tables (no reset, initial-block clear), as used for FPGA synthesis
if [ ${#SEL[@]} -eq 0 ]; then run fg512 512 256 10 3 1 0; fi

echo "----"; echo "$fails failing runs (details in $RES)"
exit $((fails > 0))
