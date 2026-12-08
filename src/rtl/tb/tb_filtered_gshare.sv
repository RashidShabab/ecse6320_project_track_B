// tb_filtered_gshare.sv - replays golden vectors from the C++ model (gen_vectors.cc)
// and requires the RTL to make the same prediction for every committed branch.
//
//   iverilog -g2012 -o tb -Ptb_filtered_gshare.GSHARE_ENTRIES=128 ... \
//       tb/tb_filtered_gshare.sv src/filtered_gshare.sv
//   vvp tb +vectors=build/vectors/x.txt
//
// Per branch: predict (check against the vector) -> if mispredicted: optionally some
// random wrong-path predictions, then fix -> commit. The C++ model has no wrong path,
// so identical committed predictions also prove that fix restores the history.
// Prints one line: "RESULT PASS|FAIL branches=.. mispredicts=.. wrong_path=.. errors=..".
`timescale 1ns/1ps

module tb_filtered_gshare;
    parameter int PC_W             = 64;
    parameter int PC_SHIFT         = 1;
    parameter int GSHARE_ENTRIES   = 1024;
    parameter int CTR_BITS         = 2;
    parameter int HIST_BITS        = 11;
    parameter int FILTER_ENTRIES   = 512;
    parameter int CONF_BITS        = 3;
    parameter int FILTERED_IN_HIST = 1;
    parameter int RESET_TABLES     = 1;
    parameter int WRONG_PATH       = 1;   // max wrong-path predictions after a mispredict

    localparam int IDX_BITS  = $clog2(GSHARE_ENTRIES);
    localparam int FIDX_BITS = (FILTER_ENTRIES > 1) ? $clog2(FILTER_ENTRIES) : 1;
    localparam int META_W    = HIST_BITS + IDX_BITS + FIDX_BITS + 3;

    logic              clk = 1'b0;
    logic              rst_n = 1'b1;
    logic              pred_valid = 1'b0, pred_uncond = 1'b0;
    logic [PC_W-1:0]   pred_pc = '0;
    logic              pred_taken;
    logic [META_W-1:0] pred_meta;
    logic              fix_valid = 1'b0, fix_taken = 1'b0;
    logic [META_W-1:0] fix_meta = '0;
    logic              upd_valid = 1'b0, upd_taken = 1'b0;
    logic [META_W-1:0] upd_meta = '0;

    always #5 clk = ~clk;

    filtered_gshare #(
        .PC_W(PC_W), .PC_SHIFT(PC_SHIFT), .GSHARE_ENTRIES(GSHARE_ENTRIES),
        .CTR_BITS(CTR_BITS), .HIST_BITS(HIST_BITS), .FILTER_ENTRIES(FILTER_ENTRIES),
        .CONF_BITS(CONF_BITS), .FILTERED_IN_HIST(FILTERED_IN_HIST),
        .RESET_TABLES(RESET_TABLES)
    ) dut (
        .clk(clk), .rst_n(rst_n),
        .pred_valid(pred_valid), .pred_uncond(pred_uncond), .pred_pc(pred_pc),
        .pred_taken(pred_taken), .pred_meta(pred_meta),
        .fix_valid(fix_valid), .fix_meta(fix_meta), .fix_taken(fix_taken),
        .upd_valid(upd_valid), .upd_meta(upd_meta), .upd_taken(upd_taken)
    );

    reg [8*512-1:0]    vec;     // file name (plain reg string: works in every simulator)
    integer            fd, r, k, seed;
    integer            n, errors, mispred, wrongpath;
    reg [63:0]         v_pc;
    integer            v_unc, v_taken, v_exp;
    logic              p;
    logic [META_W-1:0] meta;

    initial begin
        n = 0; errors = 0; mispred = 0; wrongpath = 0; seed = 12345;
        if (!$value$plusargs("vectors=%s", vec)) begin
            $display("RESULT FAIL no +vectors=<file>");
            $finish;
        end
        fd = $fopen(vec, "r");
        if (fd == 0) begin
            $display("RESULT FAIL cannot open %0s", vec);
            $finish;
        end

        #2 rst_n = 1'b0;          // explicit 1 -> 0 edge for the asynchronous reset
        repeat (3) @(negedge clk);
        rst_n = 1'b1;
        @(negedge clk);

        r = $fscanf(fd, "%h %d %d %d\n", v_pc, v_unc, v_taken, v_exp);
        while (r == 4) begin

            // predict
            pred_valid  = 1'b1;
            pred_uncond = v_unc[0];
            pred_pc     = v_pc[PC_W-1:0];
            #1;
            p    = pred_taken;
            meta = pred_meta;
            if (p !== v_exp[0]) begin
                errors = errors + 1;
                if (errors <= 10)
                    $display("MISMATCH branch %0d pc=%h uncond=%0d: rtl=%b model=%0d",
                             n, v_pc, v_unc, p, v_exp);
            end
            @(negedge clk);
            pred_valid = 1'b0;

            // mispredicted conditional branch: wrong path, then repair the history
            if (!v_unc[0] && p != v_taken[0]) begin
                mispred = mispred + 1;
                if (WRONG_PATH > 0) begin
                    k = $unsigned($random(seed)) % (WRONG_PATH + 1);
                    repeat (k) begin
                        pred_valid  = 1'b1;
                        pred_uncond = ($unsigned($random(seed)) % 4) == 0;
                        pred_pc     = {$random(seed), $random(seed)};
                        @(negedge clk);
                        wrongpath = wrongpath + 1;
                    end
                    pred_valid = 1'b0;
                end
                fix_valid = 1'b1;
                fix_meta  = meta;
                fix_taken = v_taken[0];
                @(negedge clk);
                fix_valid = 1'b0;
            end

            // commit
            upd_valid = 1'b1;
            upd_meta  = meta;
            upd_taken = v_taken[0];
            @(negedge clk);
            upd_valid = 1'b0;
            n = n + 1;
            r = $fscanf(fd, "%h %d %d %d\n", v_pc, v_unc, v_taken, v_exp);
        end

        $fclose(fd);
        $display("RESULT %s branches=%0d mispredicts=%0d wrong_path=%0d errors=%0d",
                 (errors == 0 && n > 0) ? "PASS" : "FAIL", n, mispred, wrongpath, errors);
        $finish;
    end
endmodule
