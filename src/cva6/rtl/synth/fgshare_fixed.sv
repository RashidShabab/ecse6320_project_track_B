// Synthesis top for fgshare_core: one fixed configuration (cfg_* tied to constants and
// the MAX_* sizes equal to them), so Yosys sees the same predictor a chip would build.
// NPRED = 1 is the src/rtl predictor's interface; NPRED = 2 is what CVA6 needs (two
// 16-bit instructions per 32-bit fetch).
module fgshare_fixed #(
    parameter int NPRED = 2,
    parameter int G_LOG = 10,
    parameter int F_LOG = 0,      // with FEN = 0, no filter
    parameter int FEN   = 0,
    parameter int HIST  = 10,
    parameter int CONF  = 3,
    parameter int INH   = 1,
    parameter int FL    = (F_LOG > 0) ? F_LOG : 1,
    parameter int META_W = HIST + G_LOG + FL + 3
) (
    input  logic                    clk,
    input  logic                    rst_n,
    input  logic [NPRED-1:0]        pred_valid,
    input  logic [NPRED*64-1:0]     pred_pc,
    input  logic [NPRED-1:0]        pred_commit,
    output logic [NPRED-1:0]        pred_taken,
    output logic [NPRED*META_W-1:0] pred_meta,
    input  logic                    fix_valid,
    input  logic [META_W-1:0]       fix_meta,
    input  logic                    fix_taken,
    input  logic                    set_valid,
    input  logic [HIST-1:0]         set_ghr,
    input  logic                    upd_valid,
    input  logic [META_W-1:0]       upd_meta,
    input  logic                    upd_taken
);
    fgshare_core #(
        .PC_W(64), .PC_SHIFT(1), .NPRED(NPRED), .MAX_G_LOG(G_LOG), .MAX_F_LOG(F_LOG),
        .MAX_HIST(HIST), .CONF_W(CONF)
    ) core (
        .clk, .rst_n,
        .cfg_glog(5'(G_LOG)), .cfg_fen(FEN != 0), .cfg_flog(5'(F_LOG)), .cfg_hist(6'(HIST)),
        .cfg_conf_max(CONF'((1 << CONF) - 1)), .cfg_inhist(INH != 0),
        .pred_valid, .pred_uncond('0), .pred_pc, .pred_commit, .pred_taken, .pred_meta,
        .fix_valid, .fix_meta, .fix_taken, .set_valid, .set_ghr,
        .upd_valid, .upd_meta, .upd_taken, .ghr_o()
    );
endmodule
