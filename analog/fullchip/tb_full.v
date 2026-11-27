// Full-chip co-simulation testbench: hardened netlist of tt_um_rakesh_tiny_nfc in RF mode (ui[0]=0).
// uio_in = 0: the transistor-level AFE (u_ana) is selected, no hybrid. Its outputs ana_clk / ana_pause are
// driven from the transistor-level SPICE result
// (event file), i.e. the AFE->digital boundary is the only place where the two simulations meet.
`timescale 1ns/1ps
`default_nettype none
module tb_full;
    reg  [7:0] ui_in = {4'hA, 2'b00, 1'b0, 1'b0};   // UID_CFG=A, FDT_TRIM=0, PAUSE=0, MODE=0 (RF)
    wire [7:0] uo_out, uio_out, uio_oe;
    wire [7:0] ua;
    reg rst_n = 1'b0;
    tt_um_rakesh_tiny_nfc dut (.ui_in(ui_in), .uo_out(uo_out), .uio_in(8'h00), .uio_out(uio_out),
                               .uio_oe(uio_oe), .ua(ua), .ena(1'b1), .clk(1'b0), .rst_n(rst_n));
    // AFE outputs from SPICE
    reg afe_clk_r = 1'b0, afe_pause_r = 1'b0;
    initial begin force dut.ana_clk = afe_clk_r; force dut.ana_pause = afe_pause_r; end
    always @(afe_clk_r)   force dut.ana_clk   = afe_clk_r;
    always @(afe_pause_r) force dut.ana_pause = afe_pause_r;

    wire [10:0] rx_cnt = {dut.\u_core.cnt[10] , dut.\u_core.cnt[9] , dut.\u_core.cnt[8] , dut.\u_core.cnt[7] , dut.\u_core.cnt[6] , dut.\u_core.cnt[5] , dut.\u_core.cnt[4] , dut.\u_core.cnt[3] , dut.\u_core.cnt[2] , dut.\u_core.cnt[1] , dut.\u_core.cnt[0] };
    integer fd, fl, r, sig, val; reg [63:0] tps; reg [63:0] tend;
    initial begin
        if (!$value$plusargs("tend=%d", tend)) tend = 64'd4400000000;   // ps
        $dumpfile("full.vcd");
        $dumpvars(0, tb_full.uo_out, tb_full.rst_n, tb_full.afe_clk_r, tb_full.afe_pause_r);
        $dumpvars(0, dut.core_clk, dut.crst_n, dut.lm, tb_full.rx_cnt);
        $dumpvars(0, dut.\u_core.u_rx.pflag , dut.\u_core.u_rx.s1 , dut.\u_core.u_rx.s2 ,
                     dut.\u_core.u_rx.in_frame , dut.\u_core.u_rx.phase );
        $dumpvars(0, dut.\u_core.ev , dut.\u_core.bit_vld , dut.\u_core.bit_val , dut.\u_core.sof ,
                     dut.\u_core.eof , dut.\u_core.ferr , dut.\u_core.pend_tx , dut.\u_core.u_tx.done ,
                     dut.\u_core.u_tx.cur , dut.\u_core.u_tx.in_crc );
        fd = $fopen("afe_events.txt", "r");
        fl = $fopen("lm_events.txt", "w");
        while (!$feof(fd)) begin
            r = $fscanf(fd, "%d %d %d\n", tps, sig, val);
            if (r == 3) begin
                if (tps > $realtime*1000) #((tps - $realtime*1000)/1000.0);
                if (sig == 0) afe_clk_r = val[0]; else if (sig == 1) afe_pause_r = val[0]; else rst_n = val[0];
            end
        end
        #((tend - $realtime*1000)/1000.0);
        $fclose(fl);
        $finish;
    end
    always @(uo_out[0]) $fwrite(fl, "%0d %0d\n", $realtime*1000, uo_out[0]);
    // event log of the decoder / protocol engine (cycle-accurate text trace)
    always @(posedge dut.\u_core.sof ) $display("%t SOF", $realtime);
    always @(posedge dut.\u_core.eof ) $display("%t EOF state=%0d", $realtime, uo_out[7:5]);
    always @(posedge dut.\u_core.ferr ) $display("%t FERR", $realtime);
    always @(uo_out[7:5]) $display("%t STATE %0d", $realtime, uo_out[7:5]);
endmodule
