# Genus synthesis of one predictor configuration (fgshare_fixed around fgshare_core).
# Run from src/cva6/pd through run_pd.sh, which sets:
#   CFG NPRED G_LOG F_LOG FEN HIST INH PERIOD_PS   (and ASAP7_ROOT)
# Writes build/<CFG>/syn/{netlist.v, out.sdc, area.rpt, timing.rpt, power.rpt, qor.rpt}.

source config_asap7.tcl
proc env_or {n d} { if {[info exists ::env($n)]} { return $::env($n) } { return $d } }
set CFG   [env_or CFG g1024_p2]
set OUT   build/$CFG/syn
file mkdir $OUT

set_db information_level 2
set_db hdl_error_on_blackbox true
read_libs $LIBS

read_hdl -sv [list ../rtl/fgshare_core.sv ../rtl/synth/fgshare_fixed.sv]
elaborate fgshare_fixed -parameters [list \
    [list NPRED [env_or NPRED 2]] [list G_LOG [env_or G_LOG 10]] [list F_LOG [env_or F_LOG 0]] \
    [list FEN [env_or FEN 0]] [list HIST [env_or HIST 10]] [list CONF [env_or CONF 3]] \
    [list INH [env_or INH 1]]]
# Genus names the elaborated top fgshare_fixed_NPRED2_G_LOG10_...; innovus.tcl and collect.py expect fgshare_fixed
rename_obj [get_db designs] fgshare_fixed
check_design -unresolved
read_sdc constraints.sdc

set_db syn_generic_effort high
set_db syn_map_effort     high
set_db syn_opt_effort     high
syn_generic
syn_map
syn_opt

report_area             > $OUT/area.rpt
report_gates            > $OUT/gates.rpt
report_timing -nworst 5 > $OUT/timing.rpt
report_power            > $OUT/power.rpt
report_qor              > $OUT/qor.rpt
write_hdl               > $OUT/netlist.v
write_sdc               > $OUT/out.sdc
puts "PD-DONE genus $CFG"
exit
