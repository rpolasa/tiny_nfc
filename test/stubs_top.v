// Behavioural stand-ins for the two AFEs (top-level digital simulation, RTL and gate level).
// Analog behaviour is verified separately in SPICE (analog/spice, full-chip co-simulation).
`timescale 1ns/1ps
module nfc_afe_ana (
`ifdef USE_POWER_PINS
    inout wire VDD, inout wire VSS,
`endif
    inout wire rf_in, output wire clk_out, output wire pause_out,
    inout wire tm_out, inout wire tm_ext,
    input wire tm_s1, input wire tm_s2, input wire tm_s3, input wire tm_s4,
    input wire tm_s5, input wire tm_s6, input wire tm_s7, input wire tm_buf, input wire tm_byp);
    assign clk_out   = tb_top.ana_clk;
    assign pause_out = tb_top.ana_pause;
    wire [8:0] tm_ctl = {tm_byp, tm_buf, tm_s7, tm_s6, tm_s5, tm_s4, tm_s3, tm_s2, tm_s1};
endmodule
`ifndef GL
module nfc_afe (
`ifdef USE_POWER_PINS
    inout wire VDD, inout wire VSS,
`endif
    inout wire rf_in, output wire clk_out, output wire pause_out, inout wire vt_mon);
    assign clk_out   = tb_top.sc_clk;
    assign pause_out = tb_top.sc_pause;
endmodule
`endif
module nfc_res320k (inout wire r0, inout wire r1, inout wire vsub); endmodule
module nfc_cap1p (inout wire c0, inout wire c1); endmodule
