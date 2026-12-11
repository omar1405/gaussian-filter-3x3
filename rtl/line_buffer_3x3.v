// SPDX-License-Identifier: MIT
// -----------------------------------------------------------------------------
// line_buffer_3x3
//   Streaming 3x3 window generator for raster-scan images.
//
//   * Accepts one pixel per clock (s_valid may have gaps of any length).
//   * Emits one 3x3 window per input pixel, centred on every pixel of the
//     image, so the output image has the same size as the input image.
//   * Border pixels are filled by the PAD mode: 0 = zero, 1 = replicate
//     (clamp to edge), 2 = reflect-101 (mirror without repeating the edge,
//     OpenCV BORDER_REFLECT_101).
//   * After the last pixel of a frame the block runs IMG_W+1 flush shifts on
//     its own to emit the last row, one every FLUSH_GAP+1 cycles. A new frame
//     (s_sof) must not start during the flush: leave at least
//     (IMG_W+1)*(FLUSH_GAP+1) idle cycles between frames. FLUSH_GAP > 0 is for
//     consumers that take several cycles per window (for example a
//     stochastic-computing core); the default 0 flushes one shift per clock.
//
//   Storage: two (IMG_W-3)-deep delay memories (block RAM / LUTRAM on FPGAs)
//   plus nine pixel registers. This replaces the 2*IMG_W+3 register shift
//   chain of the 2023 version.
//
//   Window order (row-major), centre = w4:
//       w0 w1 w2        m_window[k*DW +: DW] = wk
//       w3 w4 w5
//       w6 w7 w8
//
//   Latency: the window centred on pixel n is valid 1 cycle after the input
//   shift that completes it, i.e. after pixel n+IMG_W+1 has been accepted.
//
//   Author : Omar Elsayed. First version 2023 (BEng FYP, UTM); revised 2026.
// -----------------------------------------------------------------------------
`timescale 1ns / 1ps
`default_nettype none

module line_buffer_3x3 #(
    parameter integer DW    = 8,      // pixel width
    parameter integer IMG_W = 256,    // image width  (>= 4)
    parameter integer IMG_H = 256,    // image height (>= 2)
    parameter integer PAD   = 1,      // 0 zero, 1 replicate, 2 reflect-101
    parameter integer FLUSH_GAP = 0   // idle cycles between flush shifts (>= 0)
) (
    input  wire              clk,
    input  wire              rst_n,
    // pixel stream in
    input  wire              s_valid,
    input  wire              s_sof,       // with s_valid: first pixel of a frame
    input  wire [DW-1:0]     s_data,
    // window stream out
    output reg               m_valid,
    output reg               m_sof,       // window of pixel (0,0)
    output reg               m_eof,       // window of the last pixel
    output reg  [9*DW-1:0]   m_window
);
    localparam integer N     = IMG_W * IMG_H;
    localparam integer LAST  = N + IMG_W + 1;          // shifts per frame
    localparam integer PW    = $clog2(LAST + 1);
    localparam integer XW    = $clog2(IMG_W);
    localparam integer YW    = $clog2(IMG_H);
    localparam integer DEPTH = IMG_W - 3;               // delay memory depth
    localparam integer AW    = (DEPTH > 1) ? $clog2(DEPTH) : 1;
    localparam integer C0    = IMG_W + 2;               // shift that completes the window of (0,0)
    localparam integer DM1   = DEPTH - 1;
    localparam integer XM1   = IMG_W - 1;
    localparam integer YM1   = IMG_H - 1;

    // ------------------------------------------------------------------------
    // Frame sequencing: pos counts shifts done in the current frame.
    // ------------------------------------------------------------------------
    reg  [PW-1:0] pos;
    wire          idle     = (pos == LAST[PW-1:0]);
    wire          flushing = (pos >= N[PW-1:0]) && !idle;
    wire          start    = s_valid && (s_sof || idle);
    wire          take     = s_valid && (start || pos < N[PW-1:0]);
    wire          flush_go;
    wire          shift    = take || (flushing && flush_go);
    wire [PW-1:0] pos_next = start ? {{(PW-1){1'b0}}, 1'b1} : pos + 1'b1;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)      pos <= LAST[PW-1:0];
        else if (shift)  pos <= pos_next;
    end

    // Optional pacing of the flush: one shift every FLUSH_GAP+1 cycles.
    generate
        if (FLUSH_GAP > 0) begin : g_flush_gap
            localparam integer GW = $clog2(FLUSH_GAP + 1);
            reg [GW-1:0] gap;
            always @(posedge clk or negedge rst_n) begin
                if (!rst_n)                      gap <= {GW{1'b0}};
                else if (!flushing || flush_go)  gap <= {GW{1'b0}};
                else                             gap <= gap + 1'b1;
            end
            assign flush_go = (gap == FLUSH_GAP[GW-1:0]);
        end else begin : g_no_gap
            assign flush_go = 1'b1;
        end
    endgenerate

    // ------------------------------------------------------------------------
    // Delay line: taps t0..t2, t_W..t_W+2, t_2W..t_2W+2 of the raster stream.
    // ------------------------------------------------------------------------
    reg  [DW-1:0] t0, t1, t2, tw0, tw1, tw2, tv0, tv1, tv2;
    wire [DW-1:0] d_in = take ? s_data : {DW{1'b0}};
    reg  [DW-1:0] mem_a [0:DEPTH-1];
    reg  [DW-1:0] mem_b [0:DEPTH-1];
    reg  [AW-1:0] ptr;

    always @(posedge clk) begin
        if (shift) begin
            t0  <= d_in;  t1  <= t0;  t2  <= t1;
            mem_a[ptr] <= t2;   tw0 <= mem_a[ptr];
            tw1 <= tw0;   tw2 <= tw1;
            mem_b[ptr] <= tw2;  tv0 <= mem_b[ptr];
            tv1 <= tv0;   tv2 <= tv1;
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            ptr <= {AW{1'b0}};
        else if (shift)
            ptr <= (ptr == DM1[AW-1:0]) ? {AW{1'b0}} : ptr + 1'b1;
    end

    // ------------------------------------------------------------------------
    // Centre position of the window held in the taps.
    // ------------------------------------------------------------------------
    reg          c_valid;
    reg [XW-1:0] cx;
    reg [YW-1:0] cy;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            c_valid <= 1'b0;
            cx      <= {XW{1'b0}};
            cy      <= {YW{1'b0}};
        end else begin
            c_valid <= shift && (pos_next >= C0[PW-1:0]);
            if (shift && pos_next == C0[PW-1:0]) begin
                cx <= {XW{1'b0}};
                cy <= {YW{1'b0}};
            end else if (shift && pos_next > C0[PW-1:0]) begin
                if (cx == XM1[XW-1:0]) begin
                    cx <= {XW{1'b0}};
                    cy <= cy + 1'b1;
                end else begin
                    cx <= cx + 1'b1;
                end
            end
        end
    end

    // ------------------------------------------------------------------------
    // Border handling. Raw window (before padding):
    //   top row    = tv2 tv1 tv0      (raster offsets c-W-1, c-W, c-W+1)
    //   middle row = tw2 tw1 tw0      (c-1, c, c+1)
    //   bottom row = t2  t1  t0       (c+W-1, c+W, c+W+1)
    // ------------------------------------------------------------------------
    wire left   = (cx == 0);
    wire right  = (cx == XM1[XW-1:0]);
    wire top    = (cy == 0);
    wire bottom = (cy == YM1[YW-1:0]);

    // Fix the columns of one row: returns {l, c, r} after column padding.
    function [3*DW-1:0] pad_cols;
        input [DW-1:0] l, c, r;
        input          at_left, at_right;
        reg   [DW-1:0] nl, nr;
        begin
            nl = l; nr = r;
            if (at_left)  nl = (PAD == 0) ? {DW{1'b0}} : (PAD == 1) ? c : r;
            if (at_right) nr = (PAD == 0) ? {DW{1'b0}} : (PAD == 1) ? c : l;
            pad_cols = {nl, c, nr};
        end
    endfunction

    wire [3*DW-1:0] row_t = pad_cols(tv2, tv1, tv0, left, right);
    wire [3*DW-1:0] row_m = pad_cols(tw2, tw1, tw0, left, right);
    wire [3*DW-1:0] row_b = pad_cols(t2,  t1,  t0,  left, right);

    wire [3*DW-1:0] row_t_p = top    ? ((PAD == 0) ? {3*DW{1'b0}} : (PAD == 1) ? row_m : row_b) : row_t;
    wire [3*DW-1:0] row_b_p = bottom ? ((PAD == 0) ? {3*DW{1'b0}} : (PAD == 1) ? row_m : row_t) : row_b;

    // pad_cols packs {left, centre, right}; m_window wants w0 in the low bits.
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            m_valid  <= 1'b0;
            m_sof    <= 1'b0;
            m_eof    <= 1'b0;
            m_window <= {9*DW{1'b0}};
        end else begin
            m_valid <= c_valid;
            m_sof   <= c_valid && top && left;
            m_eof   <= c_valid && bottom && right;
            if (c_valid)
                m_window <= {row_b_p[0 +: DW], row_b_p[DW +: DW], row_b_p[2*DW +: DW],
                             row_m  [0 +: DW], row_m  [DW +: DW], row_m  [2*DW +: DW],
                             row_t_p[0 +: DW], row_t_p[DW +: DW], row_t_p[2*DW +: DW]};
        end
    end

    `ifndef SYNTHESIS  // simulation-only checks
    initial begin
        if (IMG_W < 4) $display("line_buffer_3x3: ERROR IMG_W must be >= 4");
        if (IMG_H < 2) $display("line_buffer_3x3: ERROR IMG_H must be >= 2");
    end
    always @(posedge clk)
        if (s_valid && flushing)
            $display("line_buffer_3x3: WARNING %0t pixel received during flush (inter-frame gap too short)", $time);
    `endif
endmodule

`default_nettype wire
