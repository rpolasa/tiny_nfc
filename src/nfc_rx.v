// nfc_rx.v - ISO/IEC 14443-2 Type A PCD->PICC receiver (modified Miller, 106 kbit/s)
//
// Clock domain: clk = recovered 13.56 MHz carrier. The clock STOPS during the
// reader's 100 % ASK pauses (exactly like a passive tag). Pause events are
// captured by an asynchronously-set flag (set by the AFE missing-pulse detector
// while no clock is running) and synchronised when the carrier returns.
//
// Decoding works on the number of carrier cycles counted between pause ends.
// Because the clock is absent during a pause, cnt = h*64 - P, where h = 2,3,4
// half-bit slots and P = clock-less cycles of the following pause (~10..50).
// Thresholds (130 / 194 / 300) sit midway between the classes.
//
// SPDX-License-Identifier: Apache-2.0
`default_nettype none

module nfc_rx (
    input  wire        clk,
    input  wire        rst_n,        // synchronously released reset
    input  wire        pause_async,  // 1 = carrier absent (from AFE or emulation pin)
    input  wire        cont,         // 1 = clock runs during pauses (clk pin): pauses shorter than PMIN
                                     //     synchronised cycles are glitches and produce no event
    output reg  [10:0] cnt,          // carrier cycles since last pause end (saturating)
    output reg         ev,           // pulse: a pause just ended
    output reg         bit_vld,      // decoded data bit strobe
    output reg         bit_val,
    output reg         sof,          // pulse: start of frame
    output reg         eof,          // pulse: end of frame (good)
    output reg         ferr,         // pulse: coding violation, frame aborted
    output reg         last_one      // last committed data bit was '1' (selects FDT)
);
    // ---------------------------------------------------------- pause capture
    // pflag: set asynchronously while the carrier is absent (no clock running in
    // AFE mode, so no metastability on set); released synchronously once the
    // synchronised pause level is low again.  The D input equals the set value
    // while pause is asserted, so async-set release cannot go metastable.
    reg pflag, s1, s2, s3, p1, p2;
    reg [1:0] pw;                           // synchronised pause width, saturating (continuous-clock mode)
    localparam [1:0] PMIN = 2'd2;           // 2 cycles = 0.15 us; shortest real detector output ~0.27 us
    wire done_w = s2 & ~p2;                 // pause seen AND pause over
    wire long_ok = ~cont | (pw >= PMIN);
    wire pclr   = done_w | ~rst_n;
    always @(posedge clk or posedge pause_async)
        if (pause_async) pflag <= 1'b1;
        else if (pclr)   pflag <= 1'b0;

    always @(posedge clk) begin
        s1 <= pflag; s2 <= s1;
        p1 <= pause_async; p2 <= p1;        // level synchroniser (emulation mode: clock keeps running)
        s3 <= done_w;
        if (!s2)                      pw <= 2'd0;
        else if (p2 && pw != 2'd3)    pw <= pw + 2'd1;
    end
    wire ev_w = done_w & ~s3 & rst_n & long_ok;

    // ---------------------------------------------------------- Miller decoder
    reg in_frame, phase, prev, have_pend, pend, defer, defer_bit;

    // slot class from count
    wire too_short = (cnt < 11'd40);
    wire [2:0] h = (cnt < 11'd130) ? 3'd2 : (cnt < 11'd194) ? 3'd3 : 3'd4;

    always @(posedge clk) begin
        if (!rst_n) begin
            cnt <= 11'h7FF; ev <= 1'b0; in_frame <= 1'b0; phase <= 1'b0; prev <= 1'b0;
            have_pend <= 1'b0; pend <= 1'b0; defer <= 1'b0; defer_bit <= 1'b0;
            bit_vld <= 1'b0; bit_val <= 1'b0; sof <= 1'b0; eof <= 1'b0; ferr <= 1'b0;
            last_one <= 1'b0;
        end else begin
            ev <= ev_w;
            bit_vld <= 1'b0; sof <= 1'b0; eof <= 1'b0; ferr <= 1'b0;
            if (ev_w)                     cnt <= 11'd0;
            else if (cnt != 11'h7FF && !p2) cnt <= cnt + 11'd1;   // do not count during a pause

            if (defer) begin                         // second bit of a 2-bit event
                defer <= 1'b0;
                if (have_pend) begin bit_vld <= 1'b1; bit_val <= pend; last_one <= pend; end
                pend <= defer_bit; have_pend <= 1'b1;
            end

            if (ev_w) begin
                if (!in_frame) begin                 // SOF (sequence Z)
                    in_frame <= 1'b1; phase <= 1'b0; prev <= 1'b0;
                    have_pend <= 1'b0; sof <= 1'b1;
                end else if (too_short) begin
                    in_frame <= 1'b0; ferr <= 1'b1;
                end else begin
                    // new pause slot parity = phase + h
                    case ({phase, h})
                        // previous pause at bit start (Z, prev bit '0')
                        {1'b0, 3'd2}: begin push1(1'b0); phase <= 1'b0; end      // Z
                        {1'b0, 3'd3}: begin push1(1'b1); phase <= 1'b1; end      // X
                        // previous pause in middle (X, prev bit '1')
                        {1'b1, 3'd2}: begin push1(1'b1); phase <= 1'b1; end      // X
                        {1'b1, 3'd3}: begin push2(1'b0); phase <= 1'b0; end      // Y,Z
                        {1'b1, 3'd4}: begin push2(1'b1); phase <= 1'b1; end      // Y,X
                        default:      begin in_frame <= 1'b0; ferr <= 1'b1; end  // Z,(none),Z illegal
                    endcase
                end
            end else if (in_frame && cnt == 11'd300) begin
                // EOF: if the last pause was a Z it was the EOF logic-0 -> drop it
                in_frame <= 1'b0; eof <= 1'b1;
                if (phase && have_pend) begin bit_vld <= 1'b1; bit_val <= pend; last_one <= pend; end
                have_pend <= 1'b0;
            end
        end
    end

    task push1(input b);
        begin
            if (have_pend) begin bit_vld <= 1'b1; bit_val <= pend; last_one <= pend; end
            pend <= b; have_pend <= 1'b1;
        end
    endtask
    task push2(input b);   // Y ('0') then b
        begin
            if (have_pend) begin bit_vld <= 1'b1; bit_val <= pend; last_one <= pend; end
            pend <= 1'b0; have_pend <= 1'b1;
            defer <= 1'b1; defer_bit <= b;
        end
    endtask
endmodule
`default_nettype wire
