#!/usr/bin/env bash
# Checks fgshare_core (the predictor inside the CVA6 model) against the gem5 C++ model's
# golden vectors, through the testbench of src/rtl. Two builds per configuration:
#   exact - core built at the tested size
#   max   - core built at its largest size, tested size chosen by the runtime cfg inputs
# Output: build/core_check.txt
set -euo pipefail
cd "$(dirname "$0")"
R=../../rtl; B=build; mkdir -p "$B/sim" "$B/vectors"
P=../../gem5/patches/0002-filtered-gshare
N=${N:-20000}
g++ -std=c++17 -O2 -I"$P/test/stub" -I"$P/src" "$R/tb/gen_vectors.cc" \
    "$P/src/cpu/pred/filtered_gshare.cc" -o "$B/gen_vectors"
RES="$B/core_check.txt"; : > "$RES"; fails=0
while read -r name G F H C I; do
    case "$name" in ''|\#*) continue;; esac
    for build in exact max; do
        def=""; [ $build = max ] && def="-DCORE_MAX"
        exe="$B/sim/$name-$build"
        iverilog -g2012 $def -o "$exe" -s tb_filtered_gshare \
            -Ptb_filtered_gshare.GSHARE_ENTRIES="$G" -Ptb_filtered_gshare.FILTER_ENTRIES="$F" \
            -Ptb_filtered_gshare.HIST_BITS="$H" -Ptb_filtered_gshare.CONF_BITS="$C" \
            -Ptb_filtered_gshare.FILTERED_IN_HIST="$I" \
            "$R/tb/tb_filtered_gshare.sv" tb/filtered_gshare_compat.sv fgshare_core.sv
        for trace in mix loop alias rand; do
            v="$B/vectors/$name-$trace.txt"
            [ -f "$v" ] && want=$(cat "$v.want") || { want=$("$B/gen_vectors" "$G" "$F" "$H" "$C" "$I" "$trace" "$N" 7 "$v"); echo "$want" > "$v.want"; }
            line=$(vvp -n "$exe" +vectors="$v" | grep '^RESULT' || echo "RESULT FAIL no output")
            got=$(echo "$line" | sed -n 's/.*mispredicts=\([0-9]*\).*/\1/p')
            verdict=PASS
            if ! echo "$line" | grep -q PASS || [ "$got" != "$want" ]; then verdict=FAIL; fails=$((fails+1)); fi
            printf "%-6s %-10s %-6s %-6s model_mispredicts=%-6s %s\n" "$verdict" "$name" "$build" "$trace" "$want" "$line" | tee -a "$RES"
        done
    done
done < "$R/configs.txt"
echo "----"; echo "$fails failing runs"
exit $((fails > 0))
