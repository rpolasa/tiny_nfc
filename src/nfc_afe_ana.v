// nfc_afe_ana - transistor-level NFC analog front end (hard macro, analog/layout/nfc_afe_ana.*)
// Schematic: analog/ana/nfc_afe_ana.spice (macro v4, unchanged in v7; LVS-clean GDS/LEF in analog/layout/nfc_afe_ana)
//   rf_in  -> AC coupling -> 2 x resistively loaded preamp -> hysteresis comparator -> OTA -> Schmitt
//          -> clk_out (recovered 13.56 MHz carrier)
//   edge differentiators reset an RC timer; Schmitt on the timer -> pause_out (missing-pulse detector)
//   analog test mux: tm_s1..tm_s7 (one-hot) pick vt / vcm / nb / pb / a2p / hp / tm_ext onto an
//   internal node; tm_buf routes it through a rail-to-rail unity-gain buffer, tm_byp directly, to tm_out
// v7: tm_ext (slot 7) carries the nfc_envpd test-mux node (tmx); tm_out is ua[1]
// SPDX-License-Identifier: Apache-2.0
`default_nettype none
(* blackbox *)
module nfc_afe_ana (
`ifdef USE_POWER_PINS
    inout  wire VDD,
    inout  wire VSS,
`endif
    inout  wire rf_in,
    output wire clk_out,
    output wire pause_out,
    inout  wire tm_out,
    inout  wire tm_ext,
    input  wire tm_s1, input wire tm_s2, input wire tm_s3, input wire tm_s4,
    input  wire tm_s5, input wire tm_s6, input wire tm_s7,
    input  wire tm_buf,
    input  wire tm_byp
);
endmodule
`default_nettype wire
