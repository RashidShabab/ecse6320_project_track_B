// filtered_gshare.sv - gshare conditional-branch predictor with a per-PC bias filter.
//
// RTL counterpart of gem5's FilteredGshareBP (gem5-patches/0002-filtered-gshare).
// With FILTER_ENTRIES = 0 it is a plain gshare, used as the baseline at equal storage.
//
// Written in the synthesizable SystemVerilog subset accepted by Icarus Verilog
// (-g2012), Yosys (read_verilog -sv) and Cadence Genus/Xcelium.
//
// Interface (one request of each kind per cycle):
//   predict : pred_valid/pred_pc/pred_uncond -> pred_taken, pred_meta (same cycle,
//             combinational table read). The speculative global history is updated at
//             the clock edge with the predicted direction (always taken if uncond).
//   fix     : a mispredicted branch resolves. The history is rebuilt from its meta
//             and real outcome; everything younger is discarded. Has priority over a
//             same-cycle predict (that predict is on the wrong path).
//   update  : a branch commits. Trains the gshare counters and the filter.
// pred_meta must travel with the branch down the pipeline and come back unchanged on
// fix_meta / upd_meta (in gem5 this is the BPHistory object).
//
// Filter entry = last outcome (1 bit) + run-length counter (CONF_BITS). A saturated
// counter marks the branch as biased: the filter predicts it, gshare is not trained
// on it (unless the filter was wrong), and, if FILTERED_IN_HIST = 0, it is not shifted
// into the global history.
//
// Storage (bits) = GSHARE_ENTRIES*CTR_BITS + FILTER_ENTRIES*(1+CONF_BITS) + HIST_BITS.

module filtered_gshare #(
    parameter int PC_W             = 64,
    parameter int PC_SHIFT         = 1,     // rv64gc: 2-byte instructions, ignore PC bit 0
    parameter int GSHARE_ENTRIES   = 1024,  // power of 2, >= 2
    parameter int CTR_BITS         = 2,
    parameter int HIST_BITS        = 11,    // >= 1; longer than log2(entries) is XOR-folded
    parameter int FILTER_ENTRIES   = 512,   // power of 2, or 0 for plain gshare
    parameter int CONF_BITS        = 3,
    parameter int FILTERED_IN_HIST = 1,
    parameter int RESET_TABLES     = 1,     // 1: tables cleared by reset (flop arrays)
                                            // 0: initial-block clear, lets FPGA tools infer RAM
    // derived; do not override
    parameter int IDX_BITS  = $clog2(GSHARE_ENTRIES),
    parameter int FIDX_BITS = (FILTER_ENTRIES > 1) ? $clog2(FILTER_ENTRIES) : 1,
    parameter int META_W    = HIST_BITS + IDX_BITS + FIDX_BITS + 3
) (
    input  logic              clk,
    input  logic              rst_n,

    input  logic              pred_valid,
    input  logic              pred_uncond,
    input  logic [PC_W-1:0]   pred_pc,
    output logic              pred_taken,
    output logic [META_W-1:0] pred_meta,

    input  logic              fix_valid,
    input  logic [META_W-1:0] fix_meta,
    input  logic              fix_taken,

    input  logic              upd_valid,
    input  logic [META_W-1:0] upd_meta,
    input  logic              upd_taken
);

    localparam int USE_FILTER = (FILTER_ENTRIES > 0) ? 1 : 0;
    localparam int FE         = (FILTER_ENTRIES > 0) ? FILTER_ENTRIES : 1;
    localparam int GE         = GSHARE_ENTRIES;
    localparam logic [CTR_BITS-1:0]  CTR_MAX  = {CTR_BITS{1'b1}};
    localparam logic [CONF_BITS-1:0] CONF_MAX = {CONF_BITS{1'b1}};
    localparam logic [FIDX_BITS-1:0] FMASK    = FE - 1;  // 0 when there is no filter

    // meta layout (LSB first): ghr | gidx | fidx | pred | filtered | uncond
    localparam int M_GHR  = 0;
    localparam int M_GIDX = M_GHR + HIST_BITS;
    localparam int M_FIDX = M_GIDX + IDX_BITS;
    localparam int M_PRED = M_FIDX + FIDX_BITS;
    localparam int M_FILT = M_PRED + 1;
    localparam int M_UNC  = M_FILT + 1;

    // ------------------------------------------------------------------ state
    logic [HIST_BITS-1:0] ghr;
    logic [CTR_BITS-1:0]  gctr  [0:GE-1];
    logic                 fdir  [0:FE-1];
    logic [CONF_BITS-1:0] fconf [0:FE-1];

    // ------------------------------------------------------------------ helpers
    // XOR-fold the history into IDX_BITS: history bit i lands on index bit i % IDX_BITS.
    function automatic logic [IDX_BITS-1:0] fold(input logic [HIST_BITS-1:0] h);
        logic [IDX_BITS-1:0] f;
        integer i;
        begin
            f = '0;
            for (i = 0; i < HIST_BITS; i = i + 1)
                f[i % IDX_BITS] = f[i % IDX_BITS] ^ h[i];
            fold = f;
        end
    endfunction

    function automatic logic [HIST_BITS-1:0] shift_in(input logic [HIST_BITS-1:0] h,
                                                      input logic t);
        logic [HIST_BITS:0] tmp;
        begin
            tmp = {h, t};
            shift_in = tmp[HIST_BITS-1:0];
        end
    endfunction

    // ------------------------------------------------------------------ predict
    logic [IDX_BITS-1:0]  p_gidx;
    logic [FIDX_BITS-1:0] p_fidx;
    logic                 p_filtered;
    logic                 p_pred;
    logic                 p_enters;

    assign p_gidx     = pred_pc[PC_SHIFT +: IDX_BITS] ^ fold(ghr);
    assign p_fidx     = pred_pc[PC_SHIFT +: FIDX_BITS] & FMASK;
    assign p_filtered = (USE_FILTER != 0) && !pred_uncond && (fconf[p_fidx] == CONF_MAX);
    assign p_pred     = pred_uncond ? 1'b1
                      : p_filtered  ? fdir[p_fidx]
                      :               gctr[p_gidx][CTR_BITS-1];
    assign p_enters   = (FILTERED_IN_HIST != 0) || !p_filtered;

    assign pred_taken = p_pred;
    assign pred_meta  = {pred_uncond, p_filtered, p_pred, p_fidx, p_gidx, ghr};

    // ------------------------------------------------------------------ fix
    logic [HIST_BITS-1:0] f_ghr;
    logic                 f_enters;
    assign f_ghr    = fix_meta[M_GHR +: HIST_BITS];
    assign f_enters = (FILTERED_IN_HIST != 0) || fix_meta[M_UNC] || !fix_meta[M_FILT];

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            ghr <= '0;
        else if (fix_valid)
            ghr <= f_enters ? shift_in(f_ghr, fix_taken) : f_ghr;
        else if (pred_valid && p_enters)
            ghr <= shift_in(ghr, p_pred);
    end

    // ------------------------------------------------------------------ update
    logic [IDX_BITS-1:0]  u_gidx;
    logic [FIDX_BITS-1:0] u_fidx;
    logic                 u_cond, u_wrong;
    logic [CTR_BITS-1:0]  u_ctr;
    logic [CONF_BITS-1:0] u_conf;

    logic                 g_we;
    logic [CTR_BITS-1:0]  g_wdata;
    logic                 f_we;
    logic                 f_wdir;
    logic [CONF_BITS-1:0] f_wconf;

    assign u_gidx  = upd_meta[M_GIDX +: IDX_BITS];
    assign u_fidx  = upd_meta[M_FIDX +: FIDX_BITS];
    assign u_cond  = upd_valid && !upd_meta[M_UNC];
    assign u_wrong = upd_meta[M_PRED] != upd_taken;
    assign u_ctr   = gctr[u_gidx];
    assign u_conf  = fconf[u_fidx];

    // gshare learns the branches the filter does not handle, plus the filter's mistakes.
    assign g_we    = u_cond && (!upd_meta[M_FILT] || u_wrong);
    assign g_wdata = upd_taken ? ((u_ctr == CTR_MAX) ? u_ctr : u_ctr + 1'b1)
                               : ((u_ctr == '0)      ? u_ctr : u_ctr - 1'b1);

    // Filter: count repeats of the last outcome; a direction change restarts the count.
    assign f_we    = u_cond && (USE_FILTER != 0);
    assign f_wdir  = upd_taken;
    assign f_wconf = (fdir[u_fidx] == upd_taken)
                   ? ((u_conf == CONF_MAX) ? u_conf : u_conf + 1'b1)
                   : '0;

    generate
        if (RESET_TABLES != 0) begin : g_reset_tables
            integer i;
            always_ff @(posedge clk or negedge rst_n) begin
                if (!rst_n) begin
                    for (i = 0; i < GE; i = i + 1) gctr[i] <= '0;
                    for (i = 0; i < FE; i = i + 1) begin
                        fdir[i]  <= 1'b0;
                        fconf[i] <= '0;
                    end
                end else begin
                    if (g_we) gctr[u_gidx] <= g_wdata;
                    if (f_we) begin
                        fdir[u_fidx]  <= f_wdir;
                        fconf[u_fidx] <= f_wconf;
                    end
                end
            end
        end else begin : g_ram_tables
            integer i;
            initial begin
                for (i = 0; i < GE; i = i + 1) gctr[i] = '0;
                for (i = 0; i < FE; i = i + 1) begin
                    fdir[i]  = 1'b0;
                    fconf[i] = '0;
                end
            end
            // plain always: the tables are also written by the initial block
            always @(posedge clk) begin
                if (g_we) gctr[u_gidx] <= g_wdata;
                if (f_we) begin
                    fdir[u_fidx]  <= f_wdir;
                    fconf[u_fidx] <= f_wconf;
                end
            end
        end
    endgenerate

endmodule
