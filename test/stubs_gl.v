// Passive macros: no digital function (blackboxes for gate-level simulation)
module nfc_res320k (inout wire r0, inout wire r1, inout wire vsub); endmodule
module nfc_cap1p (inout wire c0, inout wire c1); endmodule
// Transistor-level AFE hard macro: no digital model needed in emulation mode (outputs held low)
module nfc_afe_ana (inout wire rf_in, output wire clk_out, output wire pause_out,
    inout wire tm_out, inout wire tm_ext,
    input wire tm_s1, input wire tm_s2, input wire tm_s3, input wire tm_s4,
    input wire tm_s5, input wire tm_s6, input wire tm_s7, input wire tm_buf, input wire tm_byp);
    assign clk_out = 1'b0; assign pause_out = 1'b0;
endmodule
