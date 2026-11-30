`ifndef RW_PAGES
`define RW_PAGES 2
`endif
// Testbench wrapper: drives nfc_core directly; clock and pause come from cocotb.
`timescale 1ns/1ps
`default_nettype none
module tb_core (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       pause,
    input  wire       cont,
    input  wire [3:0] uid_cfg,
    input  wire [2:0] fdt_trim,
    output wire       lm,
    output wire [2:0] state,
    output wire       rx_ok,
    output wire       rx_bad
);
    nfc_core #(.RW_PAGES(`RW_PAGES)) dut (.clk(clk), .rst_n(rst_n), .pause_async(pause), .cont(cont), .uid_cfg(uid_cfg),
                  .fdt_trim(fdt_trim), .lm(lm), .tx_busy(), .state_o(state),
                  .rx_ok(rx_ok), .rx_bad(rx_bad));
`ifdef WAVES
    initial begin
        $dumpfile("tb_core.fst");
        $dumpvars(0, tb_core);
    end
`endif
endmodule
