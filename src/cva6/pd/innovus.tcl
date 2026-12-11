# Innovus place and route of one synthesized configuration, then GDS.
# Run from src/cva6/pd through run_pd.sh (after genus.tcl). Legacy (non-Stylus) commands.
# Reads build/<CFG>/syn/{netlist.v,out.sdc}; writes build/<CFG>/pnr/ reports, DEF, GDS.

source config_asap7.tcl
proc env_or {n d} { if {[info exists ::env($n)]} { return $::env($n) } { return $d } }
set CFG  [env_or CFG g1024_p2]
set UTIL [env_or UTIL 0.60]
set SYN  build/$CFG/syn
set OUT  build/$CFG/pnr
file mkdir $OUT

# ---- MMMC: one corner (the .lib corner from config_asap7.tcl) -------------------------
set mm [open $OUT/mmmc.tcl w]
puts $mm "create_library_set -name libs -timing {$LIBS}"
if {$QRC ne ""} {
    puts $mm "create_rc_corner -name rc -qx_tech_file {$QRC}"
} else {
    puts $mm "create_rc_corner -name rc"
}
puts $mm "create_delay_corner -name dc -library_set libs -rc_corner rc"
puts $mm "create_constraint_mode -name func -sdc_files {$SYN/out.sdc}"
puts $mm "create_analysis_view -name view -constraint_mode func -delay_corner dc"
puts $mm "set_analysis_view -setup {view} -hold {view}"
close $mm

set init_verilog   $SYN/netlist.v
set init_top_cell  fgshare_fixed
set init_lef_file  [list $TECH_LEF $CELL_LEF]
set init_mmmc_file $OUT/mmmc.tcl
set init_pwr_net   $PWR
set init_gnd_net   $GND
init_design
setDesignMode -process 7 -topRoutingLayer M6 -bottomRoutingLayer M2
setMultiCpuUsage -localCpu [env_or CPUS 8]

# ---- floorplan --------------------------------------------------------------------------
set site [lindex [dbGet [dbGet -p head.sites.class core].name] 0]
if {$site eq "" || $site eq "0x0"} { set site [lindex [dbGet head.sites.name] 0] }
puts "PD-INFO: core site $site"
floorPlan -site $site -r 1.0 $UTIL 2 2 2 2
add_tracks -honor_pitch
globalNetConnect $PWR -type pgpin -pin $PWR -all
globalNetConnect $GND -type pgpin -pin $GND -all
globalNetConnect $PWR -type tiehi
globalNetConnect $GND -type tielo
# Follow-pin rails on the standard-cell rows. (No ring/stripes: the block is small and
# this is an area/timing comparison, not a signoff power grid.)
sroute -connect corePin -nets [list $PWR $GND]

# Pins: inputs on the left, outputs on the right, clock/reset at the top.
set in_pins  [dbGet [dbGet -p top.terms.direction input].name]
set out_pins [dbGet [dbGet -p top.terms.direction output].name]
set in_pins  [lsearch -all -inline -not -regexp $in_pins {^(clk|rst_n)$}]
setPinAssignMode -pinEditInBatch true
editPin -side Left   -layer M4 -spreadType side -pin $in_pins
editPin -side Right  -layer M4 -spreadType side -pin $out_pins
editPin -side Top    -layer M5 -spreadType center -pin {clk rst_n}
setPinAssignMode -pinEditInBatch false

# ---- place, clock tree, route -------------------------------------------------------------
place_opt_design
clock_opt_design
optDesign -postCTS -hold
setNanoRouteMode -routeWithViaInPin true -drouteMinimizeLithoEffectOnLayer {t t t t t t t t t t}
routeDesign
setExtractRCMode -engine postRoute
setAnalysisMode -analysisType onChipVariation
optDesign -postRoute -setup -hold

# ---- reports and outputs ----------------------------------------------------------------
# Reports are wrapped in catch so that one command missing from this Innovus version
# does not stop the run before the GDS is written.
set fh [open $OUT/scale.txt w]; puts $fh $SCALE; close $fh
catch {report_timing -max_paths 5 > $OUT/timing.rpt}
catch {report_timing -early -max_paths 5 > $OUT/timing_hold.rpt}
catch {summaryReport -noHtml -outfile $OUT/summary.rpt}
catch {report_area > $OUT/area.rpt}
catch {report_power -outfile $OUT/power.rpt}
catch {verify_drc -limit 100000 -report $OUT/drc.rpt}
catch {verifyConnectivity -report $OUT/connectivity.rpt}
defOut -floorplan -netlist -routing $OUT/fgshare_fixed.def
saveNetlist $OUT/fgshare_fixed.pnr.v
# GDS: cell layouts merged in. Layer map: none given, so Innovus writes its LEF-derived
# layers; for a foundry-style map, ASAP7's own stream-out map can be passed with -mapFile.
streamOut $OUT/fgshare_fixed.gds -merge [list $CELL_GDS] -units 4000 -mode ALL
saveDesign $OUT/fgshare_fixed.enc
puts "PD-DONE innovus $CFG"
exit
