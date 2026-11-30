// Gate-level simulation stand-ins for the two analog hard macros (no digital function needed in emulation
// mode: outputs held low). nfc_afe_ana = macro v4 ports; nfc_envpd = v7 envelope pause detector ports.
module nfc_afe_ana (inout wire rf_in, output wire clk_out, output wire pause_out,
    inout wire tm_out, inout wire tm_ext,
    input wire tm_s1, input wire tm_s2, input wire tm_s3, input wire tm_s4,
    input wire tm_s5, input wire tm_s6, input wire tm_s7, input wire tm_buf, input wire tm_byp);
    assign clk_out = 1'b0; assign pause_out = 1'b0;
endmodule
module nfc_envpd (inout wire rf_in, output wire pause_env, inout wire tmx, inout wire ext,
    input wire s_env, input wire s_thr, input wire s_vz, input wire s_thl, input wire s_ecmp,
    input wire thr_ext, input wire th_ad, input wire th_fl, input wire th_fh);
    assign pause_env = 1'b0;
endmodule
