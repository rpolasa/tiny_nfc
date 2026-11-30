// local behavioural model of the one std cell instantiated in RTL (cloud sandbox runs only;
// the container flow uses the PDK verilog models)
`timescale 1ns/1ps
module sky130_fd_sc_hd__mux2_2 (input wire A0, input wire A1, input wire S, output wire X);
    assign X = S ? A1 : A0;
endmodule
