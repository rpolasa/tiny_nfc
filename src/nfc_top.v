/*
 * tt_um_rakesh_tiny_nfc - ISO/IEC 14443A / NFC Forum Type 2 tag, mixed-signal, SKY130
 * Copyright (c) 2026 Rakesh
 * SPDX-License-Identifier: Apache-2.0
 *
 * ua[0]  RF_IN  : attenuated/clamped antenna voltage (AC-coupled on chip)
 * ua[1]  LM     : on-chip load-modulation switch (open drain to VGND)
 *
 * ui[0]  MODE   : 0 = RF mode (AFE recovered clock + pause), 1 = emulation (clk pin + ui[1])
 * ui[1]  PAUSE  : emulation pause input (1 = carrier off)
 * ui[3:2] FDT_TRIM : response-time trim, cycles
 * ui[7:4] UID_CFG  : low nibble of UID byte 6
 *
 * uo[0]  LM_OUT : load modulation for an external MOSFET (recommended for range)
 * uo[1]  CLK_MON: core clock / 2
 * uo[2]  PAUSE_MON : AFE missing-pulse detector output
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

    // ---------------- analog front end (std cells + passive macros, see nfc_afe.v)
    nfc_afe u_afe (
`ifdef USE_POWER_PINS
        .VDD(VDPWR), .VSS(VGND),
`endif
        .rf_in(ua[0]), .lm_pad(ua[1]),
        .clk_out(afe_clk), .pause_out(afe_pause), .lm_in(lm)
    );

    // ---------------- static mode muxes (MODE must only change under reset)
    wire mode = ui_in[0];
    (* keep *) sky130_fd_sc_hd__mux2_2 u_ckmux (.A0(afe_clk), .A1(clk), .S(mode), .X(core_clk));
    assign core_pause = mode ? ui_in[1] : afe_pause;

    // ---------------- reset: async assert, sync release (in core clock domain)
    reg [1:0] rsync;
    always @(posedge core_clk or negedge rst_n)
        if (!rst_n) rsync <= 2'b00; else rsync <= {rsync[0], 1'b1};
    wire crst_n = rsync[1];

    wire [2:0] st;
    wire tx_busy, rx_ok, rx_bad;
    nfc_core #(.RW_PAGES(2)) u_core (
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

    wire _unused = &{ena, uio_in, tx_busy, 1'b0};
endmodule
`default_nettype wire
