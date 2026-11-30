// Behavioural stand-in for nfc_afe_ana v7 (top-level digital simulation, RTL and gate level).
// Analog behaviour is verified separately in SPICE (analog/ana/corners_v7.py, full-chip co-simulation).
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
    assign pause_out = tb_top.mp_pause;
    wire [8:0] tm_ctl = {tm_byp, tm_buf, tm_s7, tm_s6, tm_s5, tm_s4, tm_s3, tm_s2, tm_s1};
endmodule
module nfc_envpd (
`ifdef USE_POWER_PINS
    inout wire VDD, inout wire VSS,
`endif
    inout wire rf_in, output wire pause_env, inout wire tmx, inout wire ext,
    input wire s_env, input wire s_thr, input wire s_vz, input wire s_thl, input wire s_ecmp,
    input wire thr_ext, input wire th_ad, input wire th_fl, input wire th_fh);
    assign pause_env = tb_top.env_pause;
endmodule
