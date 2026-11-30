// Top-level testbench wrapper (RTL or gate level), v7: tt_um_rakesh_tiny_nfc with a behavioural AFE stand-in.
// The reader model drives clk (carrier) and pause; the wrapper routes them according to the configuration:
//   clk_src = 0 : AFE recovered clock = reader carrier (stops in pauses); clk pin gets junk
//   clk_src = 1 : clk pin = reader clock (continuous); AFE recovered clock gets junk
//   pause_src=1 : pause on ui[1]; both AFE pause outputs stuck at 1 (must be ignored)
//   pause_src=0 : the detector selected by psel carries the pause, the other one junk (stuck 1),
//                 except psel = 5..7 (OR): the unused detector is held at 0 (an OR input stuck at 1 would
//                 block every frame)
`timescale 1ns/1ps
`default_nettype none
module tb_top (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       pause,
    input  wire [3:0] uid_cfg,
    input  wire [1:0] fdt_trim,
    input  wire       clk_src,     // ui[0]
    input  wire       pause_src,   // uio[0]
    input  wire [2:0] psel,        // {ui[4], uio[6], uio[1]}
    input  wire [3:0] tm_sel,      // {uio[7], uio[4:2]}
    input  wire       tm_byp,      // uio[5]
    input  wire       or_env,      // psel = 3: 1 = the pause comes on the envelope output, 0 = on the MPD output
    output wire       lm,
    output wire [2:0] state,
    output wire       pause_mon
);
    wire [7:0] uo_out, uio_out, uio_oe;
    wire [7:0] ua;
    reg junk_clk = 1'b0;
    always #71.0 junk_clk = ~junk_clk;
    wire ana_clk   = clk_src ? junk_clk : clk;
    wire or_mode   = (psel == 3'd5);                           // MPD OR envelope
    wire and_mode  = (psel == 3'd6) | (psel == 3'd7);          // MPD AND envelope (fixed)
    wire env_only  = (psel != 3'd0) & ~or_mode & ~and_mode;    // PSEL 1..4
    // AND modes: or_env = 1 -> the envelope output is stuck at 1 (weak field) and the MPD carries the pause;
    //            or_env = 0 -> both carry the pause (strong field)
    wire mp_pause  = pause_src ? 1'b1 : (psel == 3'd0) ? pause : or_mode ? (or_env ? 1'b0 : pause) : and_mode ? pause : 1'b1;
    wire env_pause = pause_src ? 1'b1 : env_only ? pause : or_mode ? (or_env ? pause : 1'b0) : and_mode ? (or_env ? 1'b1 : pause) : 1'b1;
    tt_um_rakesh_tiny_nfc dut (
`ifdef USE_POWER_PINS
        .VDPWR(1'b1), .VGND(1'b0),
`endif
        .ui_in({uid_cfg[2:0], psel[2], fdt_trim, pause_src ? pause : 1'b0, clk_src}), .uo_out(uo_out),
        .uio_in({tm_sel[3], psel[1], tm_byp, tm_sel[2:0], psel[0], pause_src}), .uio_out(uio_out), .uio_oe(uio_oe),
        .ua(ua), .ena(1'b1), .clk(clk_src ? clk : junk_clk), .rst_n(rst_n));
    assign lm = uo_out[0];
    assign state = uo_out[7:5];
    assign pause_mon = uo_out[2];
`ifdef WAVES
    initial begin $dumpfile("tb_top.fst"); $dumpvars(0, tb_top); end
`endif
endmodule
`default_nettype wire
