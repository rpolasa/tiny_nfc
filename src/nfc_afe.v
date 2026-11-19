// nfc_afe.v - NFC analog front end, structural (sky130_fd_sc_hd cells + 2 passive macros)
// Mirrors analog/spice/nfc_afe.spice exactly (same instance names) for LVS/simulation.
//
//  rf_in --| nfc_cap1p |-- g1 --[inv_1]-- a1 --[Schmitt]-- q --[clkbuf_2]--> clk_out
//                          |__ 2 x nfc_res320k __|            |
//                                                             +-[8 x dlybuf]-XOR-> pls (~3 ns)
//  hi --[nfc_res320k]-- vt --[nfc_cap1p]-- VGND ;  einvp_8(A=hi,TE=pls) discharges vt
//  vt --[Schmitt]-- p --[buf_2]--> pause_out           (missing-pulse detector)
//  4 x einvp_8 (A=hi, TE=lm_in) : open-drain pull-down of lm_pad (load modulation)
//
// The Schmitt trigger is built from an OR4 (low threshold, 4 series PMOS) and a NAND4
// (high threshold, 4 series NMOS) with all inputs tied, feeding an SR latch of NAND2s.
// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module nfc_schmitt (
`ifdef USE_POWER_PINS
    inout wire VDD, inout wire VSS,
`endif
    input  wire in,
    output wire out
);
    wire sn, rn, qb;
    (* keep *) sky130_fd_sc_hd__nand4_1 xn4 (.A(in), .B(in), .C(in), .D(in), .Y(sn)
`ifdef USE_POWER_PINS
        , .VPWR(VDD), .VGND(VSS), .VPB(VDD), .VNB(VSS)
`endif
    );
    (* keep *) sky130_fd_sc_hd__or4_1 xo4 (.A(in), .B(in), .C(in), .D(in), .X(rn)
`ifdef USE_POWER_PINS
        , .VPWR(VDD), .VGND(VSS), .VPB(VDD), .VNB(VSS)
`endif
    );
    (* keep *) sky130_fd_sc_hd__nand2_1 xl1 (.A(sn), .B(qb), .Y(out)
`ifdef USE_POWER_PINS
        , .VPWR(VDD), .VGND(VSS), .VPB(VDD), .VNB(VSS)
`endif
    );
    (* keep *) sky130_fd_sc_hd__nand2_1 xl2 (.A(rn), .B(out), .Y(qb)
`ifdef USE_POWER_PINS
        , .VPWR(VDD), .VGND(VSS), .VPB(VDD), .VNB(VSS)
`endif
    );
endmodule

module nfc_afe (
`ifdef USE_POWER_PINS
    inout  wire VDD,
    inout  wire VSS,
`endif
    inout  wire rf_in,
    inout  wire lm_pad,
    output wire clk_out,
    output wire pause_out,
    input  wire lm_in
);
    wire hi, lo, g1, a1, rfm, q, d1, d2, d3, d4, d5, d6, d7, d8, pls, vt, p;

`ifdef USE_POWER_PINS
  `define PWR , .VPWR(VDD), .VGND(VSS), .VPB(VDD), .VNB(VSS)
  `define SPWR .VDD(VDD), .VSS(VSS),
`else
  `define PWR
  `define SPWR
`endif

    (* keep *) sky130_fd_sc_hd__conb_1 xtie (.HI(hi), .LO(lo) `PWR);

    // ---- clock recovery: AC coupling + self-biased inverter + Schmitt
    (* keep *) nfc_cap1p   xcin (.c1(rf_in), .c0(g1));
    (* keep *) nfc_res320k xrf1 (.r0(a1),  .r1(rfm)
`ifdef USE_POWER_PINS
        , .vsub(VSS)   // p+ guard ring = substrate = VGND
`endif
    );
    (* keep *) nfc_res320k xrf2 (.r0(rfm), .r1(g1)
`ifdef USE_POWER_PINS
        , .vsub(VSS)   // p+ guard ring = substrate = VGND
`endif
    );
    (* keep *) sky130_fd_sc_hd__inv_1 xi1 (.A(g1), .Y(a1) `PWR);
    nfc_schmitt xs1 (`SPWR .in(a1), .out(q));
    (* keep *) sky130_fd_sc_hd__clkbuf_2 xb1 (.A(q), .X(clk_out) `PWR);

    // ---- missing-pulse detector
    (* keep *) sky130_fd_sc_hd__clkdlybuf4s50_1 xd1 (.A(q), .X(d1) `PWR);
    (* keep *) sky130_fd_sc_hd__clkdlybuf4s50_1 xd2 (.A(d1), .X(d2) `PWR);
    (* keep *) sky130_fd_sc_hd__clkdlybuf4s50_1 xd3 (.A(d2), .X(d3) `PWR);
    (* keep *) sky130_fd_sc_hd__clkdlybuf4s50_1 xd4 (.A(d3), .X(d4) `PWR);
    (* keep *) sky130_fd_sc_hd__clkdlybuf4s50_1 xd5 (.A(d4), .X(d5) `PWR);
    (* keep *) sky130_fd_sc_hd__clkdlybuf4s50_1 xd6 (.A(d5), .X(d6) `PWR);
    (* keep *) sky130_fd_sc_hd__clkdlybuf4s50_1 xd7 (.A(d6), .X(d7) `PWR);
    (* keep *) sky130_fd_sc_hd__clkdlybuf4s50_1 xd8 (.A(d7), .X(d8) `PWR);
    (* keep *) sky130_fd_sc_hd__xor2_1 xx1 (.A(q), .B(d8), .X(pls) `PWR);
    (* keep *) sky130_fd_sc_hd__einvp_8 xdis (.A(hi), .TE(pls), .Z(vt) `PWR);
    (* keep *) nfc_res320k xrt (.r0(hi), .r1(vt)
`ifdef USE_POWER_PINS
        , .vsub(VSS)   // p+ guard ring = substrate = VGND
`endif
    );
    (* keep *) nfc_cap1p   xct (.c1(vt), .c0(lo));
    nfc_schmitt xs2 (`SPWR .in(vt), .out(p));
    (* keep *) sky130_fd_sc_hd__buf_2 xb2 (.A(p), .X(pause_out) `PWR);

    // ---- load modulation switch (open drain)
    (* keep *) sky130_fd_sc_hd__einvp_8 xlm0 (.A(hi), .TE(lm_in), .Z(lm_pad) `PWR);
    (* keep *) sky130_fd_sc_hd__einvp_8 xlm1 (.A(hi), .TE(lm_in), .Z(lm_pad) `PWR);
    (* keep *) sky130_fd_sc_hd__einvp_8 xlm2 (.A(hi), .TE(lm_in), .Z(lm_pad) `PWR);
    (* keep *) sky130_fd_sc_hd__einvp_8 xlm3 (.A(hi), .TE(lm_in), .Z(lm_pad) `PWR);

`undef PWR
`undef SPWR
endmodule

// Behavioural stubs of the passive macros (blackboxes for synthesis; real views = GDS/LEF)
(* blackbox *)
module nfc_res320k (inout wire r0, inout wire r1, inout wire vsub);
endmodule
(* blackbox *)
module nfc_cap1p (inout wire c0, inout wire c1);
endmodule
`default_nettype wire
