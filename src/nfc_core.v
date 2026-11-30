// nfc_core.v - ISO/IEC 14443-3 Type A + NFC Forum Type 2 Tag (64-byte static memory)
//
//  * 7-byte UID, cascade levels 1 and 2, full bit-oriented anticollision (any NVB split)
//  * REQA / WUPA / ANTICOLLISION / SELECT / HLTA
//  * Type 2: READ (0x30, 16 bytes + CRC), WRITE (0xA2, 4 bytes -> ACK/NAK)
//  * Lock bytes (page 2 bytes 2-3) have OTP (OR) semantics; CC (page 3) is ROM
//  * RW_PAGES writable data pages from page 4, remaining data pages are ROM (statically locked)
//  * Default memory image: CC + NDEF URI record "https://tinytapeout.com"
//
// All logic in the recovered-carrier clock domain.
// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module nfc_core #(
    parameter RW_PAGES = 12       // writable data pages starting at page 4 (0..12); the rest is ROM
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       pause_async,
    input  wire       cont,        // 1 = clk runs continuously (clk pin): enables the pause-width filter in nfc_rx
    input  wire [3:0] uid_cfg,     // low nibble of UID byte 6 (strap)
    input  wire [2:0] fdt_trim,    // compensates AFE + synchroniser latency (cycles, 0..7)
    output wire       lm,
    output wire       tx_busy,
    output wire [2:0] state_o,
    output reg        rx_ok,       // pulse: well-formed frame accepted
    output reg        rx_bad       // pulse: parity / CRC / coding error
);
    localparam S_IDLE = 3'd0, S_READY1 = 3'd1, S_READY2 = 3'd2, S_ACTIVE = 3'd3, S_HALT = 3'd4;

    // ---------------------------------------------------------------- receiver
    wire [10:0] cnt;
    wire ev, bit_vld, bit_val, sof, eof_r, ferr, last_one;
    reg  eof;                     // delayed one cycle so the final bit is absorbed by the deframer
    always @(posedge clk) eof <= eof_r & rst_n;
    // receiver blanking during the tag's own response (+ RX_GUARD cycles): the tag's load modulation lowers
    // the carrier at its own antenna and an envelope (or, at weak fields, missing-pulse) detector would report
    // it as reader pauses.  ISO 14443-3: the reader may not transmit during, and for >= 1172 fc after, a PICC
    // frame, so no real pause is lost.
    localparam RX_GUARD = 6'd32;
    // rx_blank is a flip-flop output (glitch-free gate on the asynchronous pause path); it follows tx_busy one
    // cycle late, far inside the >= 4-cycle reaction time of either pause detector to the tag's own modulation
    reg  [5:0] rx_gc;
    reg        rx_blank;
    always @(posedge clk)
        if (!rst_n) begin rx_gc <= 6'd0; rx_blank <= 1'b0; end
        else begin
            if (tx_busy)            rx_gc <= RX_GUARD;
            else if (rx_gc != 6'd0) rx_gc <= rx_gc - 6'd1;
            rx_blank <= tx_busy | (rx_gc != 6'd0);
        end
    wire pause_g  = pause_async & ~rx_blank;
    nfc_rx u_rx (.clk(clk), .rst_n(rst_n), .pause_async(pause_g), .cont(cont), .cnt(cnt), .ev(ev),
                 .bit_vld(bit_vld), .bit_val(bit_val), .sof(sof), .eof(eof_r), .ferr(ferr),
                 .last_one(last_one));

    // ---------------------------------------------------------------- deframer
    reg  [7:0] rb [0:6];          // received bytes (CRC bytes are checked on the fly, not stored)
    reg  [3:0] nb;                // full bytes received
    reg  [3:0] bpos;              // bit position 0..8 within byte (8 = parity)
    reg  [7:0] sh;                // shift register (LSB first -> shifted in at MSB)
    reg        par_ok, ovf;
    reg [15:0] rcrc;
    integer i;

    function [15:0] crc_step(input [15:0] c, input b);
        crc_step = (c[0] ^ b) ? ((c >> 1) ^ 16'h8408) : (c >> 1);
    endfunction

    always @(posedge clk) begin
        if (!rst_n || sof) begin
            nb <= 4'd0; bpos <= 4'd0; sh <= 8'd0; par_ok <= 1'b1; ovf <= 1'b0; rcrc <= 16'h6363;
        end else if (bit_vld) begin
            if (bpos == 4'd8) begin
                if (bit_val != ~^sh) par_ok <= 1'b0;
                if (nb == 4'd9) ovf <= 1'b1; else begin if (nb < 4'd7) rb[nb[2:0]] <= sh; nb <= nb + 4'd1; end
                bpos <= 4'd0;
            end else begin
                sh   <= {bit_val, sh[7:1]};
                rcrc <= crc_step(rcrc, bit_val);
                bpos <= bpos + 4'd1;
            end
        end
    end
    // partial (unparitied) trailing bits, right-aligned
    wire [7:0] part = sh >> (4'd8 - bpos);
    wire [6:0] nbits = {nb, 3'b000} + {3'd0, bpos};    // data bits received (parity excluded)

    // ---------------------------------------------------------------- UID / memory
    localparam [7:0] U0 = 8'h00, U1 = 8'h54, U2 = 8'h54, U3 = 8'h4E, U4 = 8'h46, U5 = 8'h43;
    wire [7:0] U6   = {4'h3, uid_cfg};
    wire [7:0] BCC0 = 8'h88 ^ U0 ^ U1 ^ U2;
    wire [7:0] BCC1 = U3 ^ U4 ^ U5 ^ U6;

    reg [7:0] lock0, lock1;
    localparam NRW = (RW_PAGES > 0) ? RW_PAGES * 4 : 1;
    reg [7:0] dat [0:NRW-1];
    // static lock bits for ROM pages (read-only) : page p locked if p >= 4+RW_PAGES
    localparam [15:0] ROM_LOCK = ~((16'h1 << (4 + RW_PAGES)) - 16'h1);
    // index into dat[]: the modulo only matters for partial RW sizes; with the full 48-byte area
    // the index is already in range, so skip it (otherwise synthesis builds a mod-48 circuit)
    localparam FULLRW = (NRW == 48);
    function [5:0] didx(input [5:0] x);
        didx = FULLRW ? x : x % NRW;
    endfunction

    function [7:0] def_dat(input integer k);   // NDEF TLV default image (pages 4..15)
        case (k)
            0: def_dat = 8'h03;  1: def_dat = 8'h14;                          // NDEF TLV, len 20
            2: def_dat = 8'hD1;  3: def_dat = 8'h01;  4: def_dat = 8'h10;  5: def_dat = 8'h55;
            6: def_dat = 8'h04;                                                // "https://"
            7: def_dat = "t";  8: def_dat = "i";  9: def_dat = "n"; 10: def_dat = "y";
           11: def_dat = "t"; 12: def_dat = "a"; 13: def_dat = "p"; 14: def_dat = "e";
           15: def_dat = "o"; 16: def_dat = "u"; 17: def_dat = "t"; 18: def_dat = ".";
           19: def_dat = "c"; 20: def_dat = "o"; 21: def_dat = "m"; 22: def_dat = 8'hFE;
           default: def_dat = 8'h00;
        endcase
    endfunction

    function [7:0] mem_byte(input [5:0] a);
        case (a[5:2])
            4'd0: case (a[1:0]) 2'd0: mem_byte = U0; 2'd1: mem_byte = U1; 2'd2: mem_byte = U2; default: mem_byte = BCC0; endcase
            4'd1: case (a[1:0]) 2'd0: mem_byte = U3; 2'd1: mem_byte = U4; 2'd2: mem_byte = U5; default: mem_byte = U6; endcase
            4'd2: case (a[1:0]) 2'd0: mem_byte = BCC1; 2'd1: mem_byte = 8'h48; 2'd2: mem_byte = lock0; default: mem_byte = lock1; endcase
            4'd3: case (a[1:0]) 2'd0: mem_byte = 8'hE1; 2'd1: mem_byte = 8'h10; 2'd2: mem_byte = 8'h06; default: mem_byte = 8'h00; endcase  // CC (ROM)
            default: mem_byte = (a < 6'd16 + 4*RW_PAGES) ? dat[didx(a - 6'd16)] : def_dat(a - 6'd16);
        endcase
    endfunction

    // cascade-level string (5 bytes) and its bit k
    reg        cl2;      // 0: CL1, 1: CL2
    function [7:0] cl_byte(input c2, input [2:0] k);
        case (k)
            3'd0: cl_byte = c2 ? U3 : 8'h88;
            3'd1: cl_byte = c2 ? U4 : U0;
            3'd2: cl_byte = c2 ? U5 : U1;
            3'd3: cl_byte = c2 ? U6 : U2;
            default: cl_byte = c2 ? BCC1 : BCC0;
        endcase
    endfunction

    // ---------------------------------------------------------------- command decode (at EOF)
    reg  [2:0] state;
    reg        halted;            // returned-to state is HALT rather than IDLE
    assign state_o = state;

    wire [7:0] cmd  = rb[0];
    wire [7:0] nvb  = rb[1];
    wire [6:0] vbits = {nvb[6:4], 3'b000} + {4'd0, nvb[2:0]};   // valid bits incl SEL+NVB
    wire [5:0] kbits = vbits[5:0] - 6'd16;                      // UID bits supplied by PCD
    wire       crc_ok = (rcrc == 16'h0000) && (bpos == 4'd0);
    wire       std_ok = par_ok && !ovf;
    wire       sel_cmd = (cmd == 8'h93 && state == S_READY1) || (cmd == 8'h95 && state == S_READY2);

    // compare received UID prefix (kbits) with the cascade string
    wire        c2sel = (cmd == 8'h95);
    wire [39:0] clv = {cl_byte(c2sel,3'd4), cl_byte(c2sel,3'd3), cl_byte(c2sel,3'd2),
                       cl_byte(c2sel,3'd1), cl_byte(c2sel,3'd0)};
    wire [3:0]  nub = nb - 4'd2;                                   // full UID bytes received
    reg  [39:0] rxv;
    integer b;
    always @* begin
        for (b = 0; b < 5; b = b + 1)
            rxv[8*b +: 8] = (b < nub) ? rb[2 + b] : (b == nub) ? part : 8'h00;
    end
    wire [39:0] mask = (40'd1 << kbits) - 40'd1;
    wire        uid_match = (((rxv ^ clv) & mask) == 40'd0);

    // response descriptor
    localparam K_ATQA = 3'd0, K_ACOL = 3'd1, K_SAK = 3'd2, K_READ = 3'd3, K_ACK = 3'd4, K_NAK = 3'd5;
    reg  [2:0] kind;
    reg  [4:0] t_nbytes;
    reg  [2:0] t_first;
    reg        t_crc, t_short, pend_tx, t_one;
    reg  [7:0] t_sak;
    reg  [2:0] t_off;              // first byte of the CL string to send
    reg  [3:0] raddr;

    wire [4:0] tbi;
    reg  [7:0] tbyte;
    always @* begin
        case (kind)
            K_ATQA:  tbyte = (tbi == 5'd0) ? 8'h44 : 8'h00;
            K_ACOL:  tbyte = cl_byte(cl2, t_off + tbi[2:0]);
            K_SAK:   tbyte = t_sak;
            K_READ:  tbyte = mem_byte({raddr, 2'b00} + {1'b0, tbi});
            K_ACK:   tbyte = 8'h0A;
            default: tbyte = 8'h00;
        endcase
    end

    // FDT: (n*128 + 84 or 20) cycles after the last pause end, n = 9
    wire [10:0] fdt = (t_one ? 11'd1236 : 11'd1172) - 11'd4 - {8'd0, fdt_trim};
    wire tx_start = pend_tx && (cnt == fdt);

    nfc_tx u_tx (.clk(clk), .rst_n(rst_n), .start(tx_start), .nbytes(t_nbytes), .first_bit(t_first),
                 .crc_en(t_crc), .short4(t_short), .byte_idx(tbi), .byte_in(tbyte), .lm(lm), .busy(tx_busy));

    // write permission for page p
    function wr_ok(input [3:0] p);
        if (p < 4'd2 || p == 4'd3) wr_ok = 1'b0;          // UID pages and CC are ROM
        else if (p == 4'd2) wr_ok = 1'b1;               // only lock bytes are affected
        else if (p >= 4'd4 + RW_PAGES) wr_ok = 1'b0;              // ROM page
        else if (p < 4'd8)  wr_ok = ~lock0[p[2:0]];
        else                wr_ok = ~lock1[p - 4'd8];
    endfunction

    wire [3:0] waddr = rb[1][3:0];
    always @(posedge clk) begin
        if (!rst_n) begin
            state <= S_IDLE; halted <= 1'b0; cl2 <= 1'b0; kind <= K_NAK; t_nbytes <= 5'd1;
            t_first <= 3'd0; t_crc <= 1'b0; t_short <= 1'b0; pend_tx <= 1'b0; t_one <= 1'b0;
            t_off <= 3'd0; raddr <= 4'd0; t_sak <= 8'h00; rx_ok <= 1'b0; rx_bad <= 1'b0;
            lock0 <= ROM_LOCK[7:0] & 8'hF8; lock1 <= ROM_LOCK[15:8];
            for (i = 0; i < NRW; i = i + 1) dat[i] <= def_dat(i);
        end else begin
            rx_ok <= 1'b0; rx_bad <= 1'b0;
            if (tx_start || ev) pend_tx <= 1'b0;            // a new pause cancels a pending reply
            if (ferr) rx_bad <= 1'b1;
            if (eof) begin
                t_one <= last_one;
                if (nb == 4'd0 && bpos == 4'd7) begin
                    // ---------------- short frame
                    if ((part[6:0] == 7'h52) || (part[6:0] == 7'h26 && state != S_HALT)) begin
                        kind <= K_ATQA; t_nbytes <= 5'd2; t_first <= 3'd0; t_crc <= 1'b0; t_short <= 1'b0;
                        pend_tx <= 1'b1; state <= S_READY1; cl2 <= 1'b0; rx_ok <= 1'b1;
                    end
                end else if (!std_ok) begin
                    rx_bad <= 1'b1;
                end else if (sel_cmd && nvb == 8'h70) begin
                    // ---------------- SELECT
                    if (nb == 4'd9 && crc_ok && uid_match) begin
                        kind <= K_SAK; t_nbytes <= 5'd1; t_first <= 3'd0; t_crc <= 1'b1; t_short <= 1'b0;
                        pend_tx <= 1'b1; rx_ok <= 1'b1;
                        t_sak <= (cmd == 8'h93) ? 8'h04 : 8'h00;
                        state <= (cmd == 8'h93) ? S_READY2 : S_ACTIVE;
                    end else if (!crc_ok) rx_bad <= 1'b1;
                end else if (sel_cmd && nb >= 4'd2 && vbits >= 7'd16 && vbits < 7'd56 &&
                             nvb[3] == 1'b0 && nbits == vbits) begin
                    // ---------------- ANTICOLLISION (bit oriented)
                    if (uid_match) begin
                        kind <= K_ACOL; t_off <= kbits[5:3]; t_first <= kbits[2:0];
                        t_nbytes <= 5'd5 - {2'd0, kbits[5:3]}; t_crc <= 1'b0; t_short <= 1'b0;
                        cl2 <= (cmd == 8'h95); pend_tx <= 1'b1; rx_ok <= 1'b1;
                    end
                end else if (bpos != 4'd0 || !crc_ok) begin
                    rx_bad <= 1'b1;
                end else if (state == S_ACTIVE) begin
                    // ---------------- Type 2 commands
                    rx_ok <= 1'b1;
                    if (cmd == 8'h30 && nb == 4'd4) begin
                        pend_tx <= 1'b1; t_first <= 3'd0; t_short <= 1'b0;
                        if (rb[1] < 8'd16) begin
                            kind <= K_READ; raddr <= rb[1][3:0]; t_nbytes <= 5'd16; t_crc <= 1'b1;
                        end else begin
                            kind <= K_NAK; t_nbytes <= 5'd1; t_crc <= 1'b0; t_short <= 1'b1;
                        end
                    end else if (cmd == 8'hA2 && nb == 4'd8) begin
                        pend_tx <= 1'b1; t_first <= 3'd0; t_nbytes <= 5'd1; t_crc <= 1'b0; t_short <= 1'b1;
                        if (rb[1] < 8'd16 && wr_ok(waddr)) begin
                            kind <= K_ACK;
                            if (waddr == 4'd2) begin
                                lock0 <= lock0 | rb[4]; lock1 <= lock1 | rb[5];
                            end else begin
                                if (RW_PAGES > 0) begin
                                    dat[didx({waddr - 4'd4, 2'b00}       )] <= rb[2];
                                    dat[didx({waddr - 4'd4, 2'b00} + 6'd1)] <= rb[3];
                                    dat[didx({waddr - 4'd4, 2'b00} + 6'd2)] <= rb[4];
                                    dat[didx({waddr - 4'd4, 2'b00} + 6'd3)] <= rb[5];
                                end
                            end
                        end else kind <= K_NAK;
                    end else if (cmd == 8'h50 && nb == 4'd4 && rb[1] == 8'h00) begin
                        state <= S_HALT; halted <= 1'b1;
                    end else begin
                        state <= halted ? S_HALT : S_IDLE;     // unknown command
                        rx_ok <= 1'b0; rx_bad <= 1'b1;
                    end
                end else if (state == S_READY1 || state == S_READY2) begin
                    state <= halted ? S_HALT : S_IDLE;
                end
            end
        end
    end
endmodule
`default_nettype wire
