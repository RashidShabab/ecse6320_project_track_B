# Cadence Genus starter script for filtered_gshare (logic synthesis, one configuration).
# Fill in the library paths for your PDK, then for example:
#   CFG=fg512 G=512 F=256 H=10 C=3 INH=1 PERIOD=0.5 genus -f cadence/genus.tcl
# (run from the src/rtl/ directory of the project). Gshare baseline: same RTL with F=0.
# RESET_TABLES=1: tables are flip-flop arrays (no SRAM macro). For a macro-based
# version, replace the gctr/fdir/fconf arrays with your memory compiler's instances.

# ---- edit for your library --------------------------------------------------
set LIB_DIR   "/path/to/pdk/lib"
set LIB_FILES {"slow.lib"}                    ;# worst-case corner .lib(s)
# ------------------------------------------------------------------------------

proc env_or {name default} { if {[info exists ::env($name)]} { return $::env($name) } { return $default } }
set CFG    [env_or CFG    fg512]
set G      [env_or G      512]
set F      [env_or F      256]
set H      [env_or H      10]
set C      [env_or C      3]
set INH    [env_or INH    1]
set PERIOD [env_or PERIOD 0.5]                 ;# ns, in the library's time unit
set OUT    "build/genus/$CFG"
file mkdir $OUT

set_db init_lib_search_path $LIB_DIR
set_db init_hdl_search_path {src}
read_libs $LIB_FILES

read_hdl -sv filtered_gshare.sv
elaborate filtered_gshare -parameters [list \
    [list GSHARE_ENTRIES $G] [list FILTER_ENTRIES $F] [list HIST_BITS $H] \
    [list CONF_BITS $C] [list FILTERED_IN_HIST $INH] [list RESET_TABLES 1]]
check_design -unresolved

set ::env(PERIOD) $PERIOD
read_sdc cadence/constraints.sdc

set_db syn_generic_effort medium
set_db syn_map_effort     medium
set_db syn_opt_effort     medium
syn_generic
syn_map
syn_opt

report_area   > $OUT/area.rpt
report_timing -max_paths 5 > $OUT/timing.rpt
report_power  > $OUT/power.rpt
report_gates  > $OUT/gates.rpt
report_qor    > $OUT/qor.rpt
write_hdl     > $OUT/filtered_gshare_netlist.v
write_sdc     > $OUT/filtered_gshare.sdc
puts "done: reports in $OUT"
