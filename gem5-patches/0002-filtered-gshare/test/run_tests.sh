#!/bin/sh
# Standalone unit tests for FilteredGshareBP, built against minimal stub gem5
# headers (./stub). No gem5 build needed. Usage: sh run_tests.sh
set -e
cd "$(dirname "$0")"
OUT=${TMPDIR:-/tmp}/fg-tests; mkdir -p "$OUT"
FLAGS="-std=c++17 -O1 -g -fsanitize=address,undefined -Istub -I../src"
g++ $FLAGS harness.cc ../src/cpu/pred/filtered_gshare.cc -o "$OUT/harness"
g++ $FLAGS wp.cc ../src/cpu/pred/filtered_gshare.cc -o "$OUT/wp"
"$OUT/harness"
"$OUT/wp"
