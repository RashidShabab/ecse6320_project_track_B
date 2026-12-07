# Timing constraints for filtered_gshare. PERIOD comes from the environment (genus.tcl).
# The predict path (pred_pc -> table read -> pred_taken/pred_meta) is combinational, as in
# a single-cycle fetch-stage predictor; its budget is set by the I/O delays below.
set period [expr {[info exists ::env(PERIOD)] ? $::env(PERIOD) : 0.5}]
create_clock -name clk -period $period [get_ports clk]
set_clock_uncertainty [expr {0.05 * $period}] [get_clocks clk]

set inputs [remove_from_collection [all_inputs] [get_ports {clk rst_n}]]
set_input_delay  [expr {0.3 * $period}] -clock clk $inputs
set_output_delay [expr {0.3 * $period}] -clock clk [all_outputs]
set_false_path -from [get_ports rst_n]
