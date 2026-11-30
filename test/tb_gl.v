// Gate-level testbench wrapper: hardened netlist of tt_um_rakesh_tiny_nfc (v7) in EMULATION mode
// (ui[0] = CLK_SRC = 1: core clock = clk pin; uio[0] = PAUSE_SRC = 1: pause = ui[1]); same signal names as tb_core.
`timescale 1ns/1ps
`default_nettype none
module tb_core (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       pause,
    input  wire [3:0] uid_cfg,
    input  wire [1:0] fdt_trim,
    input  wire       cont,        // unused at gate level (CLK_SRC = 1 is hard-wired here)
    output wire       lm,
    output wire [2:0] state
);
    wire [7:0] uo_out, uio_out, uio_oe;
    wire [7:0] ua;
    tt_um_rakesh_tiny_nfc dut (
`ifdef USE_POWER_PINS
        .VDPWR(1'b1), .VGND(1'b0),
`endif
        .ui_in({uid_cfg[2:0], 1'b0, fdt_trim, pause, 1'b1}), .uo_out(uo_out),
        .uio_in(8'h01), .uio_out(uio_out), .uio_oe(uio_oe), .ua(ua),
        .ena(1'b1), .clk(clk), .rst_n(rst_n));
    assign lm = uo_out[0];
    assign state = uo_out[7:5];
`ifdef WAVES
    initial begin $dumpfile("tb_gl.fst"); $dumpvars(0, tb_core); end
`endif
endmodule
