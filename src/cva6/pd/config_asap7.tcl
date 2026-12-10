# ASAP7 file locations for the Genus/Innovus flow. Sourced by genus.tcl and innovus.tcl.
#
# Needs $ASAP7_ROOT = a checkout of github.com/The-OpenROAD-Project/asap7sc7p5t_28.
# Every file is found by a glob, so small naming differences between releases still work;
# if a glob finds nothing, the flow stops and prints what it looked for. Paste that and
# the `ls` output of the folder so the pattern can be fixed.
#
# Scale. Innovus versions have needed ASAP7's 4x-scaled LEF/tech/QRC set (the 1x grid is
# finer than Innovus's database unit allows). The flow uses the 4x set when all three are
# present (SCALE = 4) and falls back to 1x without extraction otherwise. Timing comes from
# the .lib files and does not scale. Innovus areas are then in 4x geometry, i.e. 16x the
# real area: collect.py divides by SCALE^2. Genus areas come from the .lib and are real.
# (Unverified on this server: check the first run's numbers against the Genus area.)

proc pd_need {what pattern} {
    set f [lsort [glob -nocomplain {*}$pattern]]
    if {[llength $f] == 0} {
        puts "PD-ERROR: no $what found. Looked for: $pattern"
        exit 1
    }
    return $f
}

if {![info exists ::env(ASAP7_ROOT)]} {
    puts "PD-ERROR: set ASAP7_ROOT to the asap7sc7p5t_28 checkout (see README.md)"
    exit 1
}
set R $::env(ASAP7_ROOT)
set CORNER [expr {[info exists ::env(CORNER)] ? $::env(CORNER) : "TT"}]   ;# TT, SS or FF
set VT     [expr {[info exists ::env(VT)] ? $::env(VT) : "RVT"}]          ;# RVT, LVT, SLVT

# Timing libraries: one per cell family, chosen VT and corner. .lib or .lib.gz.
# (Some releases ship only .7z archives: unpack with `7za x <file>` first.)
set LIBS [pd_need "$VT $CORNER timing libraries" \
    [list $R/LIB/NLDM/*_${VT}_${CORNER}*.lib $R/LIB/NLDM/*_${VT}_${CORNER}*.lib.gz]]

# LEF/GDS files name the VT by a letter: _R_ (RVT), _L_ (LVT), _SL_ (SLVT).
set VL [dict get {RVT R LVT L SLVT SL} $VT]

# Physical views: prefer the 4x set (tech LEF + cell LEF + Quantus file).
set T4 [glob -nocomplain $R/techlef_misc/*tech*4x*.lef]
set L4 [glob -nocomplain $R/LEF/scaled/*_${VL}_4x*.lef]
set Q4 [glob -nocomplain $R/qrc/*typ*scaled4x* $R/qrc/*scaled4x*]
if {[llength $T4] && [llength $L4] && [llength $Q4]} {
    set SCALE 4
    set TECH_LEF [lindex [lsort $T4] 0]
    set CELL_LEF [lindex [lsort $L4] 0]
    set QRC      [lindex [lsort $Q4] 0]
} else {
    set SCALE 1
    set TECH_LEF [lindex [pd_need "1x tech LEF" [list $R/techlef_misc/*tech*1x*.lef $R/techlef_misc/*.lef]] 0]
    set CELL_LEF [lindex [pd_need "1x cell LEF" [list $R/LEF/*_${VL}_1x*.lef $R/LEF/*_${VL}_*.lef]] 0]
    set QRC ""
    puts "PD-WARNING: no complete 4x LEF/QRC set; using 1x LEF without Quantus extraction"
}
set CELL_GDS [lindex [pd_need "cell GDS" [list $R/GDS/*_${VL}_*.gds]] 0]

# Power pins of the ASAP7 cells.
set PWR VDD
set GND VSS

puts "PD-CONFIG: corner=$CORNER vt=$VT scale=$SCALE"
puts "PD-CONFIG: [llength $LIBS] libs in [file dirname [lindex $LIBS 0]]"
puts "PD-CONFIG: tech=$TECH_LEF"
puts "PD-CONFIG: cells=$CELL_LEF"
puts "PD-CONFIG: qrc=$QRC"
puts "PD-CONFIG: gds=$CELL_GDS"
