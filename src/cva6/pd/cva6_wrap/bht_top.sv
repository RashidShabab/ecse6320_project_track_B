// Synthesis top for CVA6's own branch history table (core/frontend/bht.sv), built exactly
// as frontend.sv builds it for cv64a6_imafdc_sv39 (128 entries, 2 predictions per fetch).
// The structs become plain ports.
module bht_top
  import ariane_pkg::*;
#(
    parameter config_pkg::cva6_cfg_t CVA6Cfg = build_config_pkg::build_config(cva6_config_pkg::cva6_cfg)
) (
    input  logic                              clk_i,
    input  logic                              rst_ni,
    input  logic                              flush_bp_i,
    input  logic                              debug_mode_i,
    input  logic [CVA6Cfg.VLEN-1:0]           vpc_i,
    input  logic                              upd_valid_i,
    input  logic [CVA6Cfg.VLEN-1:0]           upd_pc_i,
    input  logic                              upd_taken_i,
    output logic [CVA6Cfg.INSTR_PER_FETCH-1:0] pred_valid_o,
    output logic [CVA6Cfg.INSTR_PER_FETCH-1:0] pred_taken_o
);
  typedef struct packed {
    logic                    valid;
    logic [CVA6Cfg.VLEN-1:0] pc;
    logic                    taken;
  } bht_update_t;

  bht_update_t upd;
  assign upd = '{valid: upd_valid_i, pc: upd_pc_i, taken: upd_taken_i};
  bht_prediction_t [CVA6Cfg.INSTR_PER_FETCH-1:0] pred;

  bht #(
      .CVA6Cfg     (CVA6Cfg),
      .bht_update_t(bht_update_t),
      .NR_ENTRIES  (CVA6Cfg.BHTEntries)
  ) i_bht (
      .clk_i,
      .rst_ni,
      .flush_bp_i,
      .debug_mode_i,
      .vpc_i,
      .bht_update_i    (upd),
      .bht_prediction_o(pred)
  );

  for (genvar i = 0; i < CVA6Cfg.INSTR_PER_FETCH; i++) begin : g_out
    assign pred_valid_o[i] = pred[i].valid;
    assign pred_taken_o[i] = pred[i].taken;
  end
endmodule
