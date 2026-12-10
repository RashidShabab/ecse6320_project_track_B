// fgshare_core.sv - filtered gshare with NPRED predictions per cycle and runtime sizing.
//
// Same algorithm as src/rtl/src/filtered_gshare.sv (and gem5's FilteredGshareBP), changed
// in two ways for use inside CVA6:
//   1. NPRED predict ports per cycle. Port i sees the speculative history after ports
//      0..i-1, which can only be used if they are all predicted not taken, so two
//      branches in one fetch block are predicted as if they came one after the other.
//   2. Table sizes, history length, confidence limit and filter on/off are inputs
//      (cfg_*) under compile-time maxima (MAX_*). Unused table entries are never indexed,
//      so a run with cfg_glog = g behaves exactly like a 2^g-entry table. One Verilator
//      model then covers every configuration of a sweep. For synthesis, tie cfg_* to
//      constants and set MAX_* to the same values.
//
// Interface, per cycle:
//   predict : pred_valid[i]/pred_uncond[i]/pred_pc[i] -> pred_taken[i], pred_meta[i]
//             (combinational). pred_commit[i] says the branch was accepted (consumed by
//             the fetch queue): only then does the history shift. Accepted ports must
//             be a prefix of the valid ones (0..k-1).
//   fix     : a mispredicted branch resolved; history = shift(meta.ghr, real outcome).
//   set     : load the history directly (pipeline flush without a mispredict).
//   update  : a branch resolved/committed; trains the tables from its meta.
// fix > set > predict for the history register.
//
// Meta layout (LSB first): ghr[MAX_HIST] | gidx[MAX_G_LOG] | fidx[MAX_F_LOG] | pred | filtered | uncond

module fgshare_core #(
    parameter int PC_W      = 64,
    parameter int PC_SHIFT  = 1,
    parameter int NPRED     = 2,
    parameter int MAX_G_LOG = 14,
    parameter int MAX_F_LOG = 13,
    parameter int MAX_HIST  = 24,
    parameter int CTR_BITS  = 2,
    parameter int CONF_W    = 5,
    // derived; do not override
    parameter int FL        = (MAX_F_LOG > 0) ? MAX_F_LOG : 1,
    parameter int META_W    = MAX_HIST + MAX_G_LOG + FL + 3
) (
    input  logic                    clk,
    input  logic                    rst_n,

    // runtime configuration (hold constant while running)
    input  logic [4:0]              cfg_glog,      // 1..MAX_G_LOG
    input  logic                    cfg_fen,       // filter present
    input  logic [4:0]              cfg_flog,      // 0..MAX_F_LOG (2^cfg_flog filter entries)
    input  logic [5:0]              cfg_hist,      // 1..MAX_HIST
    input  logic [CONF_W-1:0]       cfg_conf_max,  // 2^conf_bits - 1
    input  logic                    cfg_inhist,    // filtered branches enter the history

    input  logic [NPRED-1:0]        pred_valid,
    input  logic [NPRED-1:0]        pred_uncond,
    input  logic [NPRED*PC_W-1:0]   pred_pc,
    input  logic [NPRED-1:0]        pred_commit,
    output logic [NPRED-1:0]        pred_taken,
    output logic [NPRED*META_W-1:0] pred_meta,

    input  logic                    fix_valid,
    input  logic [META_W-1:0]       fix_meta,
    input  logic                    fix_taken,

    input  logic                    set_valid,
    input  logic [MAX_HIST-1:0]     set_ghr,

    input  logic                    upd_valid,
    input  logic [META_W-1:0]       upd_meta,
    input  logic                    upd_taken,

    output logic [MAX_HIST-1:0]     ghr_o
);
    localparam int GE = 1 << MAX_G_LOG;
    localparam int FE = 1 << FL;
    localparam logic [CTR_BITS-1:0] CTR_MAX = {CTR_BITS{1'b1}};

    localparam int M_GHR  = 0;
    localparam int M_GIDX = M_GHR + MAX_HIST;
    localparam int M_FIDX = M_GIDX + MAX_G_LOG;
    localparam int M_PRED = M_FIDX + FL;
    localparam int M_FILT = M_PRED + 1;
    localparam int M_UNC  = M_FILT + 1;

    // ------------------------------------------------------------------ state
    logic [MAX_HIST-1:0] ghr;
    logic [CTR_BITS-1:0] gctr  [0:GE-1];
    logic                fdir  [0:FE-1];
    logic [CONF_W-1:0]   fconf [0:FE-1];

    initial begin
        for (int i = 0; i < GE; i++) gctr[i] = '0;
        for (int i = 0; i < FE; i++) begin
            fdir[i]  = 1'b0;
            fconf[i] = '0;
        end
    end

    // ------------------------------------------------------------------ masks
    logic [MAX_HIST-1:0]  hmask;
    logic [MAX_G_LOG-1:0] gmask;
    logic [FL-1:0]        fmask;
    always_comb begin
        hmask = '0;
        for (int i = 0; i < MAX_HIST; i++) hmask[i] = (i < cfg_hist);
        gmask = '0;
        for (int i = 0; i < MAX_G_LOG; i++) gmask[i] = (i < cfg_glog);
        fmask = '0;
        for (int i = 0; i < FL; i++) fmask[i] = (i < cfg_flog);
    end

    // History bit i lands on index bit (i mod cfg_glog).
    function automatic logic [MAX_G_LOG-1:0] fold(input logic [MAX_HIST-1:0] h,
                                                   input logic [4:0] glog);
        logic [MAX_G_LOG-1:0] f;
        int j;
        f = '0;
        j = 0;
        for (int i = 0; i < MAX_HIST; i++) begin
            f[j] = f[j] ^ h[i];
            j = (j + 1 == glog) ? 0 : j + 1;
        end
        fold = f;
    endfunction

    function automatic logic [MAX_HIST-1:0] shift_in(input logic [MAX_HIST-1:0] h,
                                                     input logic t,
                                                     input logic [MAX_HIST-1:0] m);
        logic [MAX_HIST:0] tmp;
        tmp = {h, t};
        shift_in = tmp[MAX_HIST-1:0] & m;
    endfunction

    // ------------------------------------------------------------------ predict
    // Port i is only used when ports 0..i-1 are predicted not taken (a taken branch ends
    // the fetch block), so its history assumes exactly that: earlier branches shift in 0.
    // This keeps port i's table read off the critical path of port i-1's prediction.
    // The history register itself takes the real prediction of the last accepted port.
    logic [MAX_HIST-1:0] h_chain [0:NPRED];   // history seen by port i
    logic [MAX_HIST-1:0] h_next;              // history after the accepted ports
    logic [NPRED-1:0]    p_filt;

    always_comb begin
        logic [PC_W-1:0]      pc;
        logic [MAX_G_LOG-1:0] gidx;
        logic [FL-1:0]        fidx;
        logic                 pred, enters;
        h_chain[0] = ghr;
        h_next     = ghr;
        pred_taken = '0;
        pred_meta  = '0;
        p_filt     = '0;
        for (int i = 0; i < NPRED; i++) begin
            pc   = pred_pc[i*PC_W +: PC_W];
            gidx = (pc[PC_SHIFT +: MAX_G_LOG] ^ fold(h_chain[i], cfg_glog)) & gmask;
            fidx = pc[PC_SHIFT +: FL] & fmask;
            p_filt[i] = cfg_fen && !pred_uncond[i] && (fconf[fidx] == cfg_conf_max);
            pred = pred_uncond[i] ? 1'b1
                 : p_filt[i]      ? fdir[fidx]
                 :                  gctr[gidx][CTR_BITS-1];
            enters = cfg_inhist || !p_filt[i];
            pred_taken[i] = pred;
            pred_meta[i*META_W +: META_W] = {pred_uncond[i], p_filt[i], pred, fidx, gidx, h_chain[i]};
            h_chain[i+1] = (pred_valid[i] && enters) ? shift_in(h_chain[i], 1'b0, hmask) : h_chain[i];
            if (pred_valid[i] && pred_commit[i])
                h_next = enters ? shift_in(h_chain[i], pred, hmask) : h_chain[i];
        end
    end

    // ------------------------------------------------------------------ history
    logic [MAX_HIST-1:0] f_ghr;
    logic                f_enters;
    assign f_ghr    = fix_meta[M_GHR +: MAX_HIST];
    assign f_enters = cfg_inhist || fix_meta[M_UNC] || !fix_meta[M_FILT];

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n)          ghr <= '0;
        else if (fix_valid)  ghr <= f_enters ? shift_in(f_ghr, fix_taken, hmask) : f_ghr;
        else if (set_valid)  ghr <= set_ghr & hmask;
        else                 ghr <= h_next;
    end
    assign ghr_o = ghr;

    // ------------------------------------------------------------------ update
    logic [MAX_G_LOG-1:0] u_gidx;
    logic [FL-1:0]        u_fidx;
    logic                 u_cond, u_wrong;
    logic [CTR_BITS-1:0]  u_ctr;
    logic [CONF_W-1:0]    u_conf;
    assign u_gidx  = upd_meta[M_GIDX +: MAX_G_LOG];
    assign u_fidx  = upd_meta[M_FIDX +: FL];
    assign u_cond  = upd_valid && !upd_meta[M_UNC];
    assign u_wrong = upd_meta[M_PRED] != upd_taken;
    assign u_ctr   = gctr[u_gidx];
    assign u_conf  = fconf[u_fidx];

    always_ff @(posedge clk) begin
        // gshare learns what the filter does not handle, plus the filter's mistakes
        if (u_cond && (!upd_meta[M_FILT] || u_wrong))
            gctr[u_gidx] <= upd_taken ? ((u_ctr == CTR_MAX) ? u_ctr : u_ctr + 1'b1)
                                      : ((u_ctr == '0)      ? u_ctr : u_ctr - 1'b1);
        // filter: count repeats of the last outcome; a direction change restarts it
        if (u_cond && cfg_fen) begin
            fdir[u_fidx]  <= upd_taken;
            fconf[u_fidx] <= (fdir[u_fidx] == upd_taken)
                           ? ((u_conf >= cfg_conf_max) ? cfg_conf_max : u_conf + 1'b1)
                           : '0;
        end
    end
endmodule
