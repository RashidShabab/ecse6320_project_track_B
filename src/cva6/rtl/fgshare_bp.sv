// fgshare_bp.sv - CVA6 glue for fgshare_core (filtered gshare).
//
// CVA6's stock predictors (bht, bht2lvl) are indexed by PC only and trained from the
// resolved branch alone. A global-history predictor also needs, at resolve time, the
// history and table indices it used at fetch, and CVA6 does not carry predictor state
// down the pipeline. This module keeps it in a small queue of in-flight conditional
// branches (like BOOM's fetch target queue):
//   fetch   : every conditional branch accepted by the instruction queue pushes
//             {pc, meta}; the speculative history shifts in its predicted direction.
//   resolve : CVA6 resolves branches in program order, one per cycle, so the resolved
//             branch is the queue head (checked by PC). Its meta trains the tables; on a
//             mispredict the history is rebuilt from it.
//   flush   : the controller flushes the frontend on every mispredict, exception, fence
//             and CSR side effect, in the same cycle; all queued branches are younger
//             than the flush point, so the queue is cleared and the history is reloaded
//             from the last resolved branch.
// A resolved branch that is not the queue head is counted as a desync (ev_desync_o) and
// not trained on; this should stay at ~0 and is reported with every run.
//
// Runtime configuration (simulation plusargs, read once at time 0):
//   +bp_mode=0|1   0: stock CVA6 BHT drives the frontend, 1: this predictor
//   +bp_glog=N     log2 gshare counters        +bp_hist=N  history bits
//   +bp_fen=0|1    filter present              +bp_flog=N  log2 filter entries
//   +bp_conf=N     filter confidence bits      +bp_inhist=0|1 filtered branches in history
module fgshare_bp #(
    parameter config_pkg::cva6_cfg_t CVA6Cfg = config_pkg::cva6_cfg_empty,
    parameter type bp_resolve_t = logic,
    parameter int NPRED     = CVA6Cfg.INSTR_PER_FETCH,
    parameter int MAX_G_LOG = 14,
    parameter int MAX_F_LOG = 13,
    parameter int MAX_HIST  = 24,
    parameter int CONF_W    = 5,
    parameter int QDEPTH    = 32
) (
    input  logic                                   clk_i,
    input  logic                                   rst_ni,
    input  logic                                   flush_i,
    input  logic [NPRED-1:0]                       pred_valid_i,   // slot holds a cond. branch
    input  logic [NPRED-1:0][CVA6Cfg.VLEN-1:0]     pred_pc_i,
    input  logic [NPRED-1:0]                       pred_commit_i,  // slot consumed by the queue
    output logic [NPRED-1:0]                       pred_taken_o,
    input  bp_resolve_t                            resolved_branch_i,
    output logic                                   use_o,          // +bp_mode=1
    output logic                                   ev_filtered_o,  // resolved branch was filtered
    output logic                                   ev_filter_miss_o,
    output logic                                   ev_desync_o
);
    localparam int FL     = (MAX_F_LOG > 0) ? MAX_F_LOG : 1;
    localparam int META_W = MAX_HIST + MAX_G_LOG + FL + 3;
    localparam int M_FIDX = MAX_HIST + MAX_G_LOG;
    localparam int M_PRED = M_FIDX + FL;
    localparam int M_FILT = M_PRED + 1;
    localparam int QB     = $clog2(QDEPTH);

    // ------------------------------------------------------------ configuration
    logic [4:0]        cfg_glog = 5'd10, cfg_flog = 5'd8;
    logic [5:0]        cfg_hist = 6'd10;
    logic              cfg_fen = 1'b0, cfg_inhist = 1'b1, cfg_use = 1'b1;
    logic [CONF_W-1:0] cfg_conf_max = CONF_W'(7);
`ifndef SYNTHESIS
    initial begin
        int v;
        if ($value$plusargs("bp_mode=%d", v))   cfg_use      = (v != 0);
        if ($value$plusargs("bp_glog=%d", v))   cfg_glog     = 5'(v);
        if ($value$plusargs("bp_fen=%d", v))    cfg_fen      = (v != 0);
        if ($value$plusargs("bp_flog=%d", v))   cfg_flog     = 5'(v);
        if ($value$plusargs("bp_hist=%d", v))   cfg_hist     = 6'(v);
        if ($value$plusargs("bp_conf=%d", v))   cfg_conf_max = CONF_W'((1 << v) - 1);
        if ($value$plusargs("bp_inhist=%d", v)) cfg_inhist   = (v != 0);
        $display("[fgshare_bp] mode=%0d glog=%0d hist=%0d filter=%0d flog=%0d conf_max=%0d inhist=%0d",
                 cfg_use, cfg_glog, cfg_hist, cfg_fen, cfg_flog, cfg_conf_max, cfg_inhist);
    end
`endif
    assign use_o = cfg_use;

    // ------------------------------------------------------------ in-flight queue
    logic [QDEPTH-1:0][CVA6Cfg.VLEN-1:0] q_pc;
    logic [QDEPTH-1:0][META_W-1:0]       q_meta;
    logic [QB-1:0]                       q_head, q_tail;
    logic [QB:0]                         q_count;

    logic [NPRED*META_W-1:0] p_meta;
    logic [MAX_HIST-1:0]     arch_q, arch_d;

    logic              res, head_ok, upd, fix;
    logic [META_W-1:0] h_meta;
    assign res     = resolved_branch_i.valid && (resolved_branch_i.cf_type == ariane_pkg::Branch);
    assign h_meta  = q_meta[q_head];
    assign head_ok = (q_count != 0) && (q_pc[q_head] == resolved_branch_i.pc);
    assign upd     = res && head_ok;
    assign fix     = upd && resolved_branch_i.is_mispredict;

    // history after the resolved branch (what a flush restores)
    always_comb begin
        logic enters;
        enters = 1'b1;
        arch_d = arch_q;
        if (upd) begin
            enters = cfg_inhist || !h_meta[M_FILT];
            arch_d = enters ? {h_meta[MAX_HIST-2:0], resolved_branch_i.is_taken}
                            : h_meta[MAX_HIST-1:0];
        end
    end

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) begin
            q_head <= '0; q_tail <= '0; q_count <= '0; arch_q <= '0;
        end else begin
            arch_q <= arch_d;
            if (flush_i || (res && !head_ok)) begin
                q_head <= '0; q_tail <= '0; q_count <= '0;
            end else begin
                logic [QB-1:0] t;
                logic [QB:0]   c;
                t = q_tail;
                c = q_count - (upd ? 1 : 0);
                for (int i = 0; i < NPRED; i++)
                    if (pred_valid_i[i] && pred_commit_i[i] && int'(c) < QDEPTH) begin
                        q_pc[t]   <= pred_pc_i[i];
                        q_meta[t] <= p_meta[i*META_W +: META_W];
                        t = t + 1'b1;
                        c = c + 1'b1;
                    end
                q_tail  <= t;
                q_count <= c;
                if (upd) q_head <= q_head + 1'b1;
            end
        end
    end

    fgshare_core #(
        .PC_W(CVA6Cfg.VLEN), .PC_SHIFT(1), .NPRED(NPRED),
        .MAX_G_LOG(MAX_G_LOG), .MAX_F_LOG(MAX_F_LOG), .MAX_HIST(MAX_HIST), .CONF_W(CONF_W)
    ) i_core (
        .clk(clk_i), .rst_n(rst_ni),
        .cfg_glog, .cfg_fen, .cfg_flog, .cfg_hist, .cfg_conf_max, .cfg_inhist,
        .pred_valid (pred_valid_i),
        .pred_uncond('0),
        .pred_pc    (pred_pc_i),
        .pred_commit(pred_commit_i & {NPRED{!flush_i}}),
        .pred_taken (pred_taken_o),
        .pred_meta  (p_meta),
        .fix_valid  (fix),
        .fix_meta   (h_meta),
        .fix_taken  (resolved_branch_i.is_taken),
        .set_valid  (flush_i),
        .set_ghr    (arch_d),
        .upd_valid  (upd),
        .upd_meta   (h_meta),
        .upd_taken  (resolved_branch_i.is_taken),
        .ghr_o      ()
    );

    assign ev_filtered_o    = upd && h_meta[M_FILT];
    assign ev_filter_miss_o = upd && h_meta[M_FILT] && (h_meta[M_PRED] != resolved_branch_i.is_taken);
    assign ev_desync_o      = res && !head_ok;
endmodule
