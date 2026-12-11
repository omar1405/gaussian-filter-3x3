// SPDX-License-Identifier: MIT
// -----------------------------------------------------------------------------
// gaussian3x3_core
//   3x3 symmetric smoothing kernel
//        [ C E C ]
//        [ E M E ] / 2^SHIFT
//        [ C E C ]
//   Default C,E,M,SHIFT = 19,32,52,8 (sigma about 0.85, sum 256): the
//   coefficients of the 2023 thesis design. Use 1,2,4,4 for the binomial
//   kernel. With ROUND = 1 the result is rounded to nearest, else truncated.
//   The result saturates at 2^DW-1 (only reachable if the sum exceeds 2^SHIFT).
//
//   Because the kernel is symmetric, the four corners and the four edges are
//   added first and multiplied once: 3 constant multiplies instead of 9.
//   Pipeline: (1) group sums  (2) constant products  (3) total + round + clip.
//   Latency: 3 cycles. Throughput: one window per cycle.
//
//   Author : Omar Elsayed. First version 2023 (BEng FYP, UTM); revised 2026.
// -----------------------------------------------------------------------------
`timescale 1ns / 1ps
`default_nettype none

module gaussian3x3_core #(
    parameter integer DW    = 8,
    parameter integer C     = 19,   // corner weight
    parameter integer E     = 32,   // edge weight
    parameter integer M     = 52,   // centre weight
    parameter integer SHIFT = 8,    // divide by 2^SHIFT
    parameter integer ROUND = 1
) (
    input  wire            clk,
    input  wire            rst_n,
    input  wire            in_valid,
    input  wire            in_sof,
    input  wire            in_eof,
    input  wire [9*DW-1:0] in_window,
    output reg             out_valid,
    output reg             out_sof,
    output reg             out_eof,
    output reg  [DW-1:0]   out_pixel
);
    localparam integer KMAX = (C > E) ? ((C > M) ? C : M) : ((E > M) ? E : M);
    localparam integer KW   = $clog2(KMAX + 1);
    localparam integer GW   = DW + 2;                  // sum of 4 pixels
    localparam integer AW   = GW + KW + 2;             // accumulator
    localparam integer RB   = (ROUND != 0) ? (1 << (SHIFT - 1)) : 0;   // rounding bias
    localparam integer MAXV = (1 << DW) - 1;

    function [GW-1:0] px;              // pixel k, zero-extended to GW bits
        input [9*DW-1:0] w;
        input integer    k;
        px = {{(GW-DW){1'b0}}, w[k*DW +: DW]};
    endfunction

    // Stage 1: corner and edge group sums.
    reg [GW-1:0] s_cor, s_edg;
    reg [DW-1:0] s_mid;
    // Stage 2: weighted groups.
    reg [AW-1:0] p_cor, p_edg, p_mid;
    reg [1:0]    v, s, e;                  // valid/sof/eof of stages 1 and 2

    wire [AW-1:0] total   = p_cor + p_edg + p_mid + RB[AW-1:0];
    wire [AW-1:0] shifted = total >> SHIFT;

    always @(posedge clk) begin
        s_cor <= px(in_window, 0) + px(in_window, 2) + px(in_window, 6) + px(in_window, 8);
        s_edg <= px(in_window, 1) + px(in_window, 3) + px(in_window, 5) + px(in_window, 7);
        s_mid <= in_window[4*DW +: DW];
        p_cor <= {{(AW-GW){1'b0}}, s_cor} * C[AW-1:0];
        p_edg <= {{(AW-GW){1'b0}}, s_edg} * E[AW-1:0];
        p_mid <= {{(AW-DW){1'b0}}, s_mid} * M[AW-1:0];
        out_pixel <= (shifted > MAXV[AW-1:0]) ? {DW{1'b1}} : shifted[DW-1:0];
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            {v, s, e} <= 6'd0;
            {out_valid, out_sof, out_eof} <= 3'b000;
        end else begin
            v <= {v[0], in_valid};
            s <= {s[0], in_sof};
            e <= {e[0], in_eof};
            {out_valid, out_sof, out_eof} <= {v[1], s[1], e[1]};
        end
    end
endmodule

`default_nettype wire
