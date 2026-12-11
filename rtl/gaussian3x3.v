// SPDX-License-Identifier: MIT
// -----------------------------------------------------------------------------
// gaussian3x3
//   Streaming 3x3 Gaussian filter: line_buffer_3x3 + gaussian3x3_core.
//   Pixel stream in, pixel stream out, same frame size, so any number of
//   these blocks can be chained (cascaded) in any order.
//
//   Latency (first pixel in to first pixel out) = IMG_W + 2 + 3 cycles of
//   continuous input. Throughput: one pixel per clock.
//   Between frames leave at least IMG_W+1 idle input cycles (line flush).
//
//   Author : Omar Elsayed. First version 2023 (BEng FYP, UTM); revised 2026.
// -----------------------------------------------------------------------------
`timescale 1ns / 1ps
`default_nettype none

module gaussian3x3 #(
    parameter integer DW    = 8,
    parameter integer IMG_W = 256,
    parameter integer IMG_H = 256,
    parameter integer PAD   = 1,
    parameter integer C     = 19,
    parameter integer E     = 32,
    parameter integer M     = 52,
    parameter integer SHIFT = 8,
    parameter integer ROUND = 1
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          s_valid,
    input  wire          s_sof,
    input  wire [DW-1:0] s_data,
    output wire          m_valid,
    output wire          m_sof,
    output wire          m_eof,
    output wire [DW-1:0] m_data
);
    wire            w_valid, w_sof, w_eof;
    wire [9*DW-1:0] w_window;

    line_buffer_3x3 #(.DW(DW), .IMG_W(IMG_W), .IMG_H(IMG_H), .PAD(PAD)) u_lb (
        .clk(clk), .rst_n(rst_n),
        .s_valid(s_valid), .s_sof(s_sof), .s_data(s_data),
        .m_valid(w_valid), .m_sof(w_sof), .m_eof(w_eof), .m_window(w_window)
    );

    gaussian3x3_core #(.DW(DW), .C(C), .E(E), .M(M), .SHIFT(SHIFT), .ROUND(ROUND)) u_core (
        .clk(clk), .rst_n(rst_n),
        .in_valid(w_valid), .in_sof(w_sof), .in_eof(w_eof), .in_window(w_window),
        .out_valid(m_valid), .out_sof(m_sof), .out_eof(m_eof), .out_pixel(m_data)
    );
endmodule

`default_nettype wire
