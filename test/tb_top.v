// Top-level testbench wrapper (RTL or gate level): tt_um_rakesh_tiny_nfc with behavioural AFE
// stand-ins. The reader model drives clk (carrier clock) and pause; the wrapper routes them to the
// pins / AFE outputs according to the configuration inputs, and drives the AFE that should be
// ignored with junk (a free-running 7 MHz clock and pause stuck at 1) to prove the muxes isolate it.
`timescale 1ns/1ps
`default_nettype none
module tb_top (
    input  wire       clk,         // carrier clock from the reader model (stops in RF-mode pauses)
    input  wire       rst_n,
    input  wire       pause,       // pause flag from the reader model
    input  wire [3:0] uid_cfg,
    input  wire [1:0] fdt_trim,
    input  wire       mode,        // ui[0]
    input  wire       hybrid,      // uio[0]
    input  wire       afe_sel,     // uio[1]
    input  wire [2:0] tm_sel,      // uio[4:2]
    input  wire       tm_byp,      // uio[5]
    output wire       lm,
    output wire [2:0] state,
    output wire       pause_mon
);
    wire [7:0] uo_out, uio_out, uio_oe;
    wire [7:0] ua;
    reg junk_clk = 1'b0;
    always #71.0 junk_clk = ~junk_clk;
    // AFE stand-in outputs (read by the stub modules through hierarchical references)
    wire ana_clk   = (afe_sel == 1'b0) ? clk : junk_clk;
    wire sc_clk    = (afe_sel == 1'b1) ? clk : junk_clk;
    wire afe_p     = hybrid ? 1'b1 : pause;         // in hybrid mode the AFE pause must be ignored
    wire ana_pause = (afe_sel == 1'b0) ? afe_p : 1'b1;
    wire sc_pause  = (afe_sel == 1'b1) ? afe_p : 1'b1;
    tt_um_rakesh_tiny_nfc dut (
`ifdef USE_POWER_PINS
        .VDPWR(1'b1), .VGND(1'b0),
`endif
        .ui_in({uid_cfg, fdt_trim, (mode | hybrid) ? pause : 1'b0, mode}), .uo_out(uo_out),
        .uio_in({2'b00, tm_byp, tm_sel, afe_sel, hybrid}), .uio_out(uio_out), .uio_oe(uio_oe), .ua(ua),
        .ena(1'b1), .clk(mode ? clk : junk_clk), .rst_n(rst_n));
    assign lm = uo_out[0];
    assign state = uo_out[7:5];
    assign pause_mon = uo_out[2];
`ifdef WAVES
    initial begin $dumpfile("tb_top.fst"); $dumpvars(0, tb_top); end
`endif
endmodule
`default_nettype wire
