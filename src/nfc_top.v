/*
 * tt_um_rakesh_tiny_nfc - ISO/IEC 14443A / NFC Forum Type 2 tag, mixed-signal, SKY130
 * Copyright (c) 2026 Rakesh
 * SPDX-License-Identifier: Apache-2.0
 *
 * ua[0]  RF_IN  : attenuated/clamped antenna voltage (AC-coupled on chip, feeds both AFEs)
 * ua[1]  TEST   : analog test-mux output (Hi-Z unless uio[4:2] != 0)
 *
 * ui[0]  MODE   : 0 = RF mode (AFE recovered clock + pause), 1 = emulation (clk pin + ui[1])
 * ui[1]  PAUSE  : external pause input (1 = carrier off), used when MODE = 1 or HYBRID = 1
 * ui[3:2] FDT_TRIM : response-time trim, cycles
 * ui[7:4] UID_CFG  : low nibble of UID byte 6
 *
 * uio[0] HYBRID : 1 = AFE recovered clock + external pause on ui[1] (MODE = 0)
 * uio[1] AFE_SEL: 0 = transistor-level AFE (nfc_afe_ana), 1 = standard-cell AFE (nfc_afe)
 * uio[4:2] TM_SEL: analog test mux on ua[1]: 0 off, 1 vt, 2 vcm, 3 nb, 4 pb, 5 a2p, 6 hp,
 *                  7 std-cell AFE timer node
 * uio[5] TM_BYP : 0 = through the on-chip unity-gain buffer, 1 = direct (unbuffered)
 * uio[7:6]       unused.  All uio are inputs; MODE/HYBRID/AFE_SEL must only change under reset.
 *
 * uo[0]  LM_OUT : load modulation, drives the gate of an external MOSFET (the only LM path)
 * uo[1]  CLK_MON: core clock / 2
 * uo[2]  PAUSE_MON : selected AFE missing-pulse detector output
 * uo[3]  RX_OK  (toggles per accepted frame)   uo[4] RX_BAD (toggles per bad frame)
 * uo[7:5] STATE : 0 idle, 1 ready1, 2 ready2, 3 active, 4 halt
 */
`default_nettype none

module tt_um_rakesh_tiny_nfc (
`ifdef USE_POWER_PINS
    inout  wire       VGND,
    inout  wire       VDPWR,
`endif
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    inout  wire [7:0] ua,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    wire afe_clk, afe_pause, core_clk, core_pause, lm;
    wire ana_clk, ana_pause, sc_clk, sc_pause;
    wire tm_ext_vt;                     // std-cell AFE timer node (analog, test mux only)

    // ---------------- test-mux decode (static, straight from the uio pins)
    wire [2:0] tm_sel = uio_in[4:2];
    wire       tm_on  = |tm_sel;
    wire       tm_buf = tm_on & ~uio_in[5];
    wire       tm_byp = tm_on &  uio_in[5];

    // ---------------- primary AFE: transistor-level hard macro
    (* keep *) nfc_afe_ana u_ana (
`ifdef USE_POWER_PINS
        .VDD(VDPWR), .VSS(VGND),
`endif
        .rf_in(ua[0]), .clk_out(ana_clk), .pause_out(ana_pause),
        .tm_out(ua[1]), .tm_ext(tm_ext_vt),
        .tm_s1(tm_sel == 3'd1), .tm_s2(tm_sel == 3'd2), .tm_s3(tm_sel == 3'd3), .tm_s4(tm_sel == 3'd4),
        .tm_s5(tm_sel == 3'd5), .tm_s6(tm_sel == 3'd6), .tm_s7(tm_sel == 3'd7),
        .tm_buf(tm_buf), .tm_byp(tm_byp)
    );

    // ---------------- fallback AFE: std cells + passive macros (see nfc_afe.v)
    nfc_afe u_afe (
`ifdef USE_POWER_PINS
        .VDD(VDPWR), .VSS(VGND),
`endif
        .rf_in(ua[0]), .clk_out(sc_clk), .pause_out(sc_pause), .vt_mon(tm_ext_vt)
    );

    // ---------------- static mode muxes (MODE / HYBRID / AFE_SEL must only change under reset)
    wire mode    = ui_in[0];
    wire hybrid  = uio_in[0];
    wire afe_sel = uio_in[1];
    (* keep *) sky130_fd_sc_hd__mux2_2 u_afemux (.A0(ana_clk), .A1(sc_clk), .S(afe_sel), .X(afe_clk));
    (* keep *) sky130_fd_sc_hd__mux2_2 u_ckmux  (.A0(afe_clk), .A1(clk),    .S(mode),    .X(core_clk));
    assign afe_pause  = afe_sel ? sc_pause : ana_pause;
    assign core_pause = (mode | hybrid) ? ui_in[1] : afe_pause;

    // ---------------- reset: async assert, sync release (in core clock domain)
    reg [1:0] rsync;
    always @(posedge core_clk or negedge rst_n)
        if (!rst_n) rsync <= 2'b00; else rsync <= {rsync[0], 1'b1};
    wire crst_n = rsync[1];

    wire [2:0] st;
    wire tx_busy, rx_ok, rx_bad;
    nfc_core #(.RW_PAGES(12)) u_core (
        .clk(core_clk), .rst_n(crst_n), .pause_async(core_pause),
        .uid_cfg(ui_in[7:4]), .fdt_trim(ui_in[3:2]),
        .lm(lm), .tx_busy(tx_busy), .state_o(st), .rx_ok(rx_ok), .rx_bad(rx_bad)
    );

    // ---------------- debug outputs (toggle on every event: cheap, visible on a scope/LA)
    reg ckdiv, ok_tg, bad_tg;
    always @(posedge core_clk or negedge crst_n)
        if (!crst_n) begin ckdiv <= 1'b0; ok_tg <= 1'b0; bad_tg <= 1'b0; end
        else begin
            ckdiv  <= ~ckdiv;
            ok_tg  <= ok_tg  ^ rx_ok;
            bad_tg <= bad_tg ^ rx_bad;
        end

    assign uo_out  = {st, bad_tg, ok_tg, afe_pause, ckdiv, lm};
    assign uio_out = 8'h00;
    assign uio_oe  = 8'h00;

    wire _unused = &{ena, uio_in[7:6], tx_busy, 1'b0};
endmodule
`default_nettype wire
