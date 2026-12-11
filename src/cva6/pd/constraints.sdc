# Constraints for fgshare_fixed (the predictor alone). Times are in the library unit:
# picoseconds for ASAP7. PERIOD_PS comes from the environment (run_pd.sh).
#
# The predict path is combinational (pred_pc -> table read -> pred_taken/pred_meta), as
# in CVA6, where the prediction is used in the fetch cycle. The I/O delays give it the
# share of the cycle that is left after the address arrives and before the next-PC mux
# needs the result: here 55 % of the period (20 % in, 20 % out, 5 % clock uncertainty). Training and history
# updates are register-to-register.
set period [expr {[info exists ::env(PERIOD_PS)] ? $::env(PERIOD_PS) : 500}]
create_clock -name clk -period $period [get_ports clk]
set_clock_uncertainty [expr {0.05 * $period}] [get_clocks clk]
set_clock_transition 10 [get_clocks clk]

set inputs [remove_from_collection [all_inputs] [get_ports {clk rst_n}]]
set_input_delay  [expr {0.2 * $period}] -clock clk $inputs
set_output_delay [expr {0.2 * $period}] -clock clk [all_outputs]
set_false_path -from [get_ports rst_n]
set_load 1.0 [all_outputs]
