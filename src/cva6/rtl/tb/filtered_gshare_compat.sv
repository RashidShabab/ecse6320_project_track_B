// Drop-in replacement for src/rtl/src/filtered_gshare.sv built on fgshare_core, so the
// existing testbench (src/rtl/tb/tb_filtered_gshare.sv) and its gem5-generated golden
// vectors check the CVA6 core. Port 1 of the core is left idle (the vectors are one
// branch per cycle).
//
// +define+CORE_MAX: build the core at its largest size (16K counters, 8K filter
// entries, 24-bit history, 5-bit confidence) and select the tested size through the
// runtime cfg_* inputs, as in the CVA6 model. Without it the core is built at exactly
// the tested size.
module filtered_gshare #(
    parameter int PC_W             = 64,
    parameter int PC_SHIFT         = 1,
    parameter int GSHARE_ENTRIES   = 1024,
    parameter int CTR_BITS         = 2,
    parameter int HIST_BITS        = 11,
    parameter int FILTER_ENTRIES   = 512,
    parameter int CONF_BITS        = 3,
    parameter int FILTERED_IN_HIST = 1,
    parameter int RESET_TABLES     = 1,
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
    localparam int FLOG = (FILTER_ENTRIES > 1) ? $clog2(FILTER_ENTRIES) : 0;
`ifdef CORE_MAX
    localparam int MG = 14, MF = 13, MH = 24, CW = 5;
`else
    localparam int MG = IDX_BITS, MF = FLOG, MH = HIST_BITS, CW = CONF_BITS;
`endif
    localparam int FL = (MF > 0) ? MF : 1;
    localparam int CM  = META_W; // compat meta width
    localparam int KW  = MH + MG + FL + 3;

    // compat meta <-> core meta
    function automatic logic [KW-1:0] to_core(input logic [CM-1:0] m);
        logic [KW-1:0] k;
        k = '0;
        k[0 +: HIST_BITS]           = m[0 +: HIST_BITS];
        k[MH +: IDX_BITS]           = m[HIST_BITS +: IDX_BITS];
        k[MH + MG +: FIDX_BITS]     = m[HIST_BITS + IDX_BITS +: FIDX_BITS];
        k[MH + MG + FL +: 3]        = m[HIST_BITS + IDX_BITS + FIDX_BITS +: 3];
        return k;
    endfunction
    function automatic logic [CM-1:0] to_compat(input logic [KW-1:0] k);
        logic [CM-1:0] m;
        m = '0;
        m[0 +: HIST_BITS]                       = k[0 +: HIST_BITS];
        m[HIST_BITS +: IDX_BITS]                = k[MH +: IDX_BITS];
        m[HIST_BITS + IDX_BITS +: FIDX_BITS]    = k[MH + MG +: FIDX_BITS];
        m[HIST_BITS + IDX_BITS + FIDX_BITS +: 3] = k[MH + MG + FL +: 3];
        return m;
    endfunction

    logic [1:0]      p_taken;
    logic [2*KW-1:0] p_meta;

    fgshare_core #(
        .PC_W(PC_W), .PC_SHIFT(PC_SHIFT), .NPRED(2),
        .MAX_G_LOG(MG), .MAX_F_LOG(MF), .MAX_HIST(MH), .CTR_BITS(CTR_BITS), .CONF_W(CW)
    ) core (
        .clk, .rst_n,
        .cfg_glog    (5'(IDX_BITS)),
        .cfg_fen     (FILTER_ENTRIES > 0),
        .cfg_flog    (5'(FLOG)),
        .cfg_hist    (6'(HIST_BITS)),
        .cfg_conf_max(CW'((1 << CONF_BITS) - 1)),
        .cfg_inhist  (FILTERED_IN_HIST != 0),
        .pred_valid  ({1'b0, pred_valid}),
        .pred_uncond ({1'b0, pred_uncond}),
        .pred_pc     ({{PC_W{1'b0}}, pred_pc}),
        .pred_commit ({1'b0, pred_valid}),
        .pred_taken  (p_taken),
        .pred_meta   (p_meta),
        .fix_valid, .fix_meta(to_core(fix_meta)), .fix_taken,
        .set_valid   (1'b0),
        .set_ghr     ('0),
        .upd_valid, .upd_meta(to_core(upd_meta)), .upd_taken,
        .ghr_o       ()
    );
    assign pred_taken = p_taken[0];
    assign pred_meta  = to_compat(p_meta[0 +: KW]);
endmodule
