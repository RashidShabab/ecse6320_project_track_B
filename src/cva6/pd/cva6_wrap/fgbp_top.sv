// Synthesis top for the filtered gshare as it sits in CVA6: fgshare_bp (32-entry in-flight
// branch queue + fgshare_core) with the resolve struct as plain ports. Table sizes are fixed
// through the MAX_* parameters; synth_cva6_bp.sh turns the plusarg configuration registers
// into constants of the same values (a fixed-size build of the same hardware).
module fgbp_top
  import ariane_pkg::*;
#(
    parameter config_pkg::cva6_cfg_t CVA6Cfg = build_config_pkg::build_config(cva6_config_pkg::cva6_cfg),
    parameter int G_LOG = 10,
    parameter int F_LOG = 0,
    parameter int HIST  = 10,
    parameter int CONF  = 3
) (
    input  logic                                            clk_i,
    input  logic                                            rst_ni,
    input  logic                                            flush_i,
    input  logic [CVA6Cfg.INSTR_PER_FETCH-1:0]              pred_valid_i,
    input  logic [CVA6Cfg.INSTR_PER_FETCH-1:0][CVA6Cfg.VLEN-1:0] pred_pc_i,
    input  logic [CVA6Cfg.INSTR_PER_FETCH-1:0]              pred_commit_i,
    output logic [CVA6Cfg.INSTR_PER_FETCH-1:0]              pred_taken_o,
    input  logic                                            res_valid_i,
    input  logic [CVA6Cfg.VLEN-1:0]                         res_pc_i,
    input  logic [CVA6Cfg.VLEN-1:0]                         res_target_i,
    input  logic                                            res_mispredict_i,
    input  logic                                            res_taken_i,
    input  cf_t                                             res_cf_type_i,
    output logic                                            use_o,
    output logic                                            ev_filtered_o,
    output logic                                            ev_filter_miss_o,
    output logic                                            ev_desync_o
);
  typedef struct packed {
    logic                    valid;
    logic [CVA6Cfg.VLEN-1:0] pc;
    logic [CVA6Cfg.VLEN-1:0] target_address;
    logic                    is_mispredict;
    logic                    is_taken;
    cf_t                     cf_type;
  } bp_resolve_t;

  bp_resolve_t res;
  assign res = '{valid: res_valid_i, pc: res_pc_i, target_address: res_target_i,
                 is_mispredict: res_mispredict_i, is_taken: res_taken_i, cf_type: res_cf_type_i};

  fgshare_bp #(
      .CVA6Cfg     (CVA6Cfg),
      .bp_resolve_t(bp_resolve_t),
      .MAX_G_LOG   (G_LOG),
      .MAX_F_LOG   (F_LOG),
      .MAX_HIST    (HIST),
      .CONF_W      (CONF)
  ) i_bp (
      .clk_i,
      .rst_ni,
      .flush_i,
      .pred_valid_i,
      .pred_pc_i,
      .pred_commit_i,
      .pred_taken_o,
      .resolved_branch_i(res),
      .use_o,
      .ev_filtered_o,
      .ev_filter_miss_o,
      .ev_desync_o
  );
endmodule
