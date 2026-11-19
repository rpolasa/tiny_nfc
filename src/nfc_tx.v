// nfc_tx.v - ISO/IEC 14443-2 Type A PICC->PCD transmitter
// Manchester coding, OOK of the fc/16 (847.5 kHz) subcarrier, 106 kbit/s.
// Frame: SOF ('1') + data bits (+odd parity per byte) + optional CRC_A, then EOF (no modulation).
// Byte source is combinational (byte_idx -> byte_in) supplied by nfc_core.
// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module nfc_tx (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        start,      // pulse: begin SOF
    input  wire [4:0]  nbytes,     // data bytes before CRC (1..16)
    input  wire [2:0]  first_bit,  // first bit index inside byte 0 (anticollision split)
    input  wire        crc_en,     // append CRC_A
    input  wire        short4,     // 4-bit ACK/NAK frame (no parity)
    output wire [4:0]  byte_idx,
    input  wire [7:0]  byte_in,
    output reg         lm,         // load modulation drive (subcarrier gated)
    output reg         busy
);
    reg  [6:0]  tcnt;      // position in bit cell 0..127
    reg         cur;       // bit value of current cell
    reg  [4:0]  bidx;      // pointer: byte
    reg  [3:0]  pos;       // pointer: 0..7 data, 8 parity
    reg         in_crc, done;
    reg  [15:0] crc, crc_sh;

    assign byte_idx = bidx;

    wire [7:0] cur_byte = in_crc ? ((bidx == nbytes) ? crc_sh[7:0] : crc_sh[15:8]) : byte_in;
    wire       is_par   = (pos == 4'd8);
    wire       v        = is_par ? ~^cur_byte : cur_byte[pos[2:0]];
    wire       last_pos = short4 ? (pos == 4'd3) : is_par;
    wire       last_byte = in_crc ? (bidx == nbytes + 5'd1) : ((bidx == nbytes - 5'd1) && !crc_en);

    function [15:0] crc_step(input [15:0] c, input b);
        crc_step = (c[0] ^ b) ? ((c >> 1) ^ 16'h8408) : (c >> 1);
    endfunction

    always @(posedge clk) begin
        if (!rst_n) begin
            busy <= 1'b0; lm <= 1'b0; tcnt <= 7'd0; cur <= 1'b0; bidx <= 5'd0; pos <= 4'd0;
            in_crc <= 1'b0; done <= 1'b0; crc <= 16'h6363; crc_sh <= 16'd0;
        end else if (start) begin
            busy <= 1'b1; tcnt <= 7'd0; cur <= 1'b1;            // SOF = logic '1'
            bidx <= 5'd0; pos <= {1'b0, first_bit}; in_crc <= 1'b0; done <= 1'b0;
            crc <= 16'h6363; lm <= 1'b0;
        end else if (busy) begin
            tcnt <= tcnt + 7'd1;
            lm   <= (cur ? ~tcnt[6] : tcnt[6]) & ~tcnt[3];
            if (tcnt == 7'd127) begin
                if (done) begin
                    busy <= 1'b0; cur <= 1'b0;                 // EOF: no modulation
                end else begin
                    cur <= v;
                    if (!in_crc && !is_par) crc <= crc_step(crc, v);
                    if (last_pos) begin
                        if (last_byte) done <= 1'b1;
                        else begin
                            pos  <= 4'd0;
                            bidx <= bidx + 5'd1;
                            if (!in_crc && bidx == nbytes - 5'd1) begin
                                in_crc <= 1'b1; crc_sh <= crc;
                            end
                        end
                    end else pos <= pos + 4'd1;
                end
            end
        end else lm <= 1'b0;
    end
endmodule
`default_nettype wire
