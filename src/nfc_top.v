/*
 * tt_um_rakesh_tiny_nfc - ISO/IEC 14443A / NFC Forum Type 2 tag, mixed-signal, SKY130  (v7)
 * Copyright (c) 2026 Rakesh
 * SPDX-License-Identifier: Apache-2.0
 *
 * v7 floorplan (TT analog 2x2): digital at x < 124 um; analog region x >= 127 um: nfc_afe_ana (macro v4,
 * unchanged) and nfc_envpd (v7 envelope pause detector). The standard-cell AFE of v6 is removed.
 *
 * ua[0]  RF_IN  : attenuated/clamped antenna voltage (AC-coupled inside nfc_afe_ana)
 * ua[1]  TEST / THR : analog test-mux output, or external envelope-threshold reference when PSEL = 2
 *
 * ui[0]  CLK_SRC  : core clock. 0 = recovered carrier (stops in pauses, passive-tag behaviour),
 *                   1 = clk pin, running continuously (13.56 MHz)
 * ui[1]  PAUSE_IN : external pause input (1 = carrier off), used when PAUSE_SRC = 1
 * ui[3:2] FDT_TRIM: response-time trim, cycles (added to the automatic envelope-detector compensation)
 * ui[4]   PSEL[2]  : pause-detector select, bit 2 (see PSEL below)
 * ui[7:5] UID_CFG  : UID byte 6 = {4'h3, 1'b0, ui[7:5]} (8 UIDs; ui[7:5] = 101 gives the v6 default 0x35)
 *
 * uio[0] PAUSE_SRC: 0 = AFE pause detector selected by PSEL, 1 = ui[1]
 *   {ui[0], uio[0]} = 00 RF (carrier clock + AFE pause)   01 hybrid (carrier clock + ui[1])
 *                     10 continuous clock + AFE pause      11 emulation (clk pin + ui[1])
 * PSEL = {ui[4], uio[6], uio[1]}: pause detector
 *   0 missing-pulse detector (v6)            4 envelope, fixed threshold high (detect 60 / release 90 mV)
 *   1 envelope, adaptive threshold (0.4/0.6)  5 missing-pulse OR envelope adaptive (earliest detection)
 *   2 envelope, adaptive, reference = ua[1]    6 missing-pulse AND envelope fixed low (MPD qualified)
 *   3 envelope, fixed threshold low (30/45 mV) 7 missing-pulse AND envelope fixed high (MPD qualified)
 *   A fixed-threshold envelope output is 1 whenever the envelope is below its level, i.e. permanently at weak
 *   fields; an OR with it would block weak-field operation, so 6/7 use AND: they behave as PSEL 0 at weak fields
 *   and ignore missing-pulse pauses while the envelope shows a carrier above the fixed level.
 * {uio[7], uio[4:2]} TM_SEL: analog test mux on ua[1]: 0 off, 1 vt, 2 vcm, 3 nb, 4 pb, 5 a2p, 6 hp,
 *                  7 env, 8 thr, 9 vz, 10 thl, 11 ecmp, 12..15 off. Forced off while PSEL = 2.
 *   (fixed-threshold levels are nominal at tt 27 C: they come from Ibias x R, see analog/ana/README.md)
 * uio[5] TM_BYP : 0 = through the on-chip unity-gain buffer, 1 = direct (unbuffered)
 *   All uio are inputs.  CLK_SRC, PAUSE_SRC and PSEL must only change while rst_n is low.
 *
 * uo[0]  LM_OUT : load modulation, drives the gate of an external MOSFET (the only LM path)
 * uo[1]  CLK_MON: core clock / 2
 * uo[2]  PAUSE_MON : AFE pause selected by PSEL (independent of PAUSE_SRC, so it can be compared with ui[1])
 * uo[3]  RX_OK  (toggles per accepted frame)   uo[4] RX_BAD (toggles per bad frame)
 * uo[7:5] STATE : 0 idle, 1 ready1, 2 ready2, 3 active, 4 halt
 */
`default_nettype none

module tt_um_rakesh_tiny_nfc #(
    parameter RW_PAGES = 2,         // writable NDEF pages 4..5 (user minimum 2); digital region x < 127 um + pocket above u_ana
    parameter [2:0] ENV_FDT_COMP = 3'd2, // envelope release lag 1.5-3.8 cycles (adaptive, all corners, post-layout incl.), PSEL 1/2
    parameter [2:0] FIX_FDT_COMP = 3'd2  // envelope release lag 2.6-4.3 cycles (fixed thresholds; PSEL 4 >= 0.5 V), PSEL 3/4
) (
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
    wire ana_clk, mp_pause, env_pause, core_clk, core_pause, afe_pause, lm;

    // ---------------- static configuration (change only under reset)
    wire       clk_src   = ui_in[0];
    wire       pause_src = uio_in[0];
    wire [2:0] psel      = {ui_in[4], uio_in[6], uio_in[1]};
    wire       thr_ext   = (psel == 3'd2);
    // envelope threshold source, one-hot into the macro: adaptive (also for PSEL 0 so the envelope path can
    // be observed on the test mux), fixed low, fixed high
    wire       th_fl     = (psel == 3'd3) | (psel == 3'd6);
    wire       th_fh     = (psel == 3'd4) | (psel == 3'd7);
    wire       th_ad     = ~(th_fl | th_fh);

    // ---------------- test-mux decode (straight from the pins; all off while ua[1] is the threshold input)
    wire [3:0] tm_sel = {uio_in[7], uio_in[4:2]};
    wire       tm_on  = (tm_sel != 4'd0) & (tm_sel <= 4'd11) & ~thr_ext;
    wire       tm_buf = tm_on & ~uio_in[5];
    wire       tm_byp = tm_on &  uio_in[5];
    wire [11:1] tm_s;
    wire        tm_s7_any;              // AFE slot 7 = any envelope node (sub-selected inside nfc_envpd)
    genvar k;
    generate for (k = 1; k <= 11; k = k + 1) begin : g_tm
        assign tm_s[k] = tm_on & (tm_sel == k);
    end endgenerate
    assign tm_s7_any = |tm_s[11:7];

    // ---------------- analog: AFE macro v4 (clock recovery + missing-pulse detector + test-mux buffer, unchanged)
    //                  and the v7 envelope pause detector macro, both in the analog region (x >= 127 um)
    wire tm_x;                              // envelope test-mux node -> AFE test-mux slot 7 (analog net)
    (* keep *) nfc_afe_ana u_ana (
`ifdef USE_POWER_PINS
        .VDD(VDPWR), .VSS(VGND),
`endif
        .rf_in(ua[0]), .clk_out(ana_clk), .pause_out(mp_pause),
        .tm_out(ua[1]), .tm_ext(tm_x),
        .tm_s1(tm_s[1]), .tm_s2(tm_s[2]), .tm_s3(tm_s[3]), .tm_s4(tm_s[4]),
        .tm_s5(tm_s[5]), .tm_s6(tm_s[6]), .tm_s7(tm_s7_any),
        .tm_buf(tm_buf), .tm_byp(tm_byp)
    );
    (* keep *) nfc_envpd u_env (
`ifdef USE_POWER_PINS
        .VDD(VDPWR), .VSS(VGND),
`endif
        .rf_in(ua[0]), .pause_env(env_pause), .tmx(tm_x), .ext(ua[1]),
        .s_env(tm_s[7]), .s_thr(tm_s[8]), .s_vz(tm_s[9]), .s_thl(tm_s[10]), .s_ecmp(tm_s[11]),
        .thr_ext(thr_ext), .th_ad(th_ad), .th_fl(th_fl), .th_fh(th_fh)
    );

    // ---------------- pause-source select (combinational; the core captures pause asynchronously)
    assign afe_pause  = (psel == 3'd0) ? mp_pause :
                        (psel == 3'd5) ? (mp_pause | env_pause) :
                        (psel == 3'd6) | (psel == 3'd7) ? (mp_pause & env_pause) : env_pause;
    assign core_pause = pause_src ? ui_in[1] : afe_pause;

    // ---------------- core clock: recovered carrier or clk pin (static, change under reset only)
    (* keep *) sky130_fd_sc_hd__mux2_2 u_ckmux (.A0(ana_clk), .A1(clk), .S(clk_src), .X(core_clk));

    // ---------------- reset: async assert, sync release (in core clock domain)
    reg [1:0] rsync;
    always @(posedge core_clk or negedge rst_n)
        if (!rst_n) rsync <= 2'b00; else rsync <= {rsync[0], 1'b1};
    wire crst_n = rsync[1];

    // ---------------- FDT compensation: the envelope detector releases 1.5-4.3 cycles after the carrier
    // returns (analog/ana/res3). 2 cycles are taken off when it alone is the pause source: with the +1 cycle the
    // PSEL 0 path already has, the reply is never early (FDT_TRIM can only make it earlier, so early is not fixable).
    // PSEL 5 (OR) is released by the MPD at weak field and by the envelope at strong field: no automatic
    // correction, use FDT_TRIM = 2 at strong field. PSEL 6/7 (AND) are released by the MPD: none.
    wire        env_ad  = ~pause_src & (psel == 3'd1 || psel == 3'd2);
    wire        env_fx  = ~pause_src & (psel == 3'd3 || psel == 3'd4);
    wire [2:0]  fdt_adj = {1'b0, ui_in[3:2]} + (env_ad ? ENV_FDT_COMP : env_fx ? FIX_FDT_COMP : 3'd0);

    wire [2:0] st;
    wire tx_busy, rx_ok, rx_bad;
    nfc_core #(.RW_PAGES(RW_PAGES)) u_core (
        .clk(core_clk), .rst_n(crst_n), .pause_async(core_pause), .cont(clk_src),
        .uid_cfg({1'b0, ui_in[7:5]}), .fdt_trim(fdt_adj),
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

    wire _unused = &{ena, tx_busy, 1'b0};
endmodule
`default_nettype wire
