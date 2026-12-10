// Equivalence check: fgshare_core (port 1 assumes port 0 not taken) vs. the earlier
// version that chained port 1's history through port 0's prediction
// (build/fgshare_core_chain.sv, renamed fgshare_core_chain).
// Random predict/commit/fix/set/update traffic, small tables so that counters saturate
// and the filter engages. Every cycle: port 0 outputs, the history register, and port 1's
// outputs whenever port 1 is usable (port 0 not a branch, or predicted not taken) must match.
// +inhist=0|1 selects the history mode; run both.
`timescale 1ns/1ps
module tb_port_equiv;
    localparam int MG = 5, MF = 4, MH = 7, CW = 3, PC_W = 16;
    localparam int FL = MF, MW = MH + MG + FL + 3;

    logic clk = 0, rst_n = 0;
    always #5 clk = ~clk;

    logic [1:0] pv, pu, pc_commit;
    logic [2*PC_W-1:0] ppc;
    logic fv, ft, sv, uv, ut;
    logic [MW-1:0] fm, um;
    logic [MH-1:0] sg;
    logic [1:0] ta, tb;
    logic [2*MW-1:0] ma, mb;
    logic [MH-1:0] ga, gb;
    int inhist, errors, used1, cycles;

    `define PORTS .cfg_glog(5'd5), .cfg_fen(1'b1), .cfg_flog(5'd4), .cfg_hist(6'd7), \
        .cfg_conf_max(3'd3), .cfg_inhist(inhist[0]), \
        .pred_valid(pv), .pred_uncond(pu), .pred_pc(ppc), .pred_commit(pc_commit), \
        .fix_valid(fv), .fix_meta(fm), .fix_taken(ft), .set_valid(sv), .set_ghr(sg), \
        .upd_valid(uv), .upd_meta(um), .upd_taken(ut)

    fgshare_core #(.PC_W(PC_W), .NPRED(2), .MAX_G_LOG(MG), .MAX_F_LOG(MF), .MAX_HIST(MH),
                   .CONF_W(CW)) a (.clk, .rst_n, `PORTS, .pred_taken(ta), .pred_meta(ma), .ghr_o(ga));
    fgshare_core_chain #(.PC_W(PC_W), .NPRED(2), .MAX_G_LOG(MG), .MAX_F_LOG(MF), .MAX_HIST(MH),
                   .CONF_W(CW)) b (.clk, .rst_n, `PORTS, .pred_taken(tb), .pred_meta(mb), .ghr_o(gb));

    // a few PCs, so branches repeat and train
    function automatic logic [PC_W-1:0] rpc();
        return PC_W'({$urandom_range(0, 23), 1'b0});
    endfunction

    initial begin
        if (!$value$plusargs("inhist=%d", inhist)) inhist = 1;
        errors = 0; used1 = 0;
        {pv, pu, pc_commit, ppc, fv, ft, sv, uv, ut, fm, um, sg} = '0;
        repeat (3) @(negedge clk);
        rst_n = 1;
        for (cycles = 0; cycles < 200000; cycles++) begin
            @(negedge clk);
            pv  = $urandom_range(0, 3);
            pu  = {($urandom_range(0, 7) == 0), ($urandom_range(0, 7) == 0)} & pv;
            ppc = {rpc(), rpc()};
            fv  = $urandom_range(0, 9) == 0;
            sv  = $urandom_range(0, 19) == 0;
            uv  = $urandom_range(0, 1);
            ft  = $urandom; ut = $urandom % 4 != 0;   // mostly taken: the filter engages
            fm  = {$urandom, $urandom};
            um  = {$urandom, $urandom};
            sg  = $urandom;
            #1;   // predictions settle; commit obeys the fetch-queue rule
            pc_commit[0] = $urandom_range(0, 3) != 0;
            pc_commit[1] = pc_commit[0] && !(pv[0] && tb[0]) && ($urandom_range(0, 3) != 0);
            #1;
            if (ta[0] !== tb[0] || ma[0 +: MW] !== mb[0 +: MW] || ga !== gb) begin
                errors++;
                if (errors < 10) $display("MISMATCH port0/ghr cycle %0d", cycles);
            end
            if (!(pv[0] && tb[0])) begin
                used1++;
                if (ta[1] !== tb[1] || ma[MW +: MW] !== mb[MW +: MW]) begin
                    errors++;
                    if (errors < 10) $display("MISMATCH port1 cycle %0d", cycles);
                end
            end
        end
        $display("RESULT %s inhist=%0d cycles=%0d port1_used=%0d errors=%0d",
                 errors == 0 ? "PASS" : "FAIL", inhist, cycles, used1, errors);
        $finish;
    end
endmodule
