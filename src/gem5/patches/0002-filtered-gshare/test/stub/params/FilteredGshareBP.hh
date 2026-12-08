#pragma once
#include "cpu/pred/conditional.hh"
namespace gem5 { struct FilteredGshareBPParams : branch_prediction::ConditionalPredictorParams {
 unsigned global_predictor_size=1024, global_counter_bits=2, global_history_bits=0, filter_size=512, filter_conf_bits=3; bool filtered_in_history=true; }; }
