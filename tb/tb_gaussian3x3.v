// SPDX-License-Identifier: MIT
// Self-checking stream testbench for gaussian3x3.
// Streams FRAMES frames from IN_FILE (hex, one pixel per line) with random
// input gaps, writes every output pixel to OUT_FILE, and checks the frame
// markers. Pixel values are compared against the Python golden model by
// scripts/run_tests.py.
`timescale 1ns / 1ps
`default_nettype none

module tb_gaussian3x3;
    parameter integer DW      = 8;
    parameter integer IMG_W   = 16;
    parameter integer IMG_H   = 12;
    parameter integer PAD     = 1;
    parameter integer FRAMES  = 2;
    parameter integer GAP_PCT = 25;      // % of cycles with s_valid = 0
    parameter integer SEED    = 1;
    parameter         IN_FILE  = "build/in.hex";
    parameter         OUT_FILE = "build/out.hex";
    parameter integer C = 19, E = 32, M = 52, SHIFT = 8, ROUND = 1;

    localparam integer N = IMG_W * IMG_H;
    localparam integer OW = DW;

    reg clk = 1'b0, rst_n = 1'b0;
    reg s_valid = 1'b0, s_sof = 1'b0;
    reg [DW-1:0] s_data = {DW{1'b0}};
    wire m_valid, m_sof, m_eof;
    wire [OW-1:0] m_out;

    gaussian3x3 #(.DW(DW), .IMG_W(IMG_W), .IMG_H(IMG_H), .PAD(PAD), .C(C), .E(E), .M(M), .SHIFT(SHIFT), .ROUND(ROUND)) dut (
        .clk(clk), .rst_n(rst_n), .s_valid(s_valid), .s_sof(s_sof), .s_data(s_data),
        .m_valid(m_valid), .m_sof(m_sof), .m_eof(m_eof), .m_data(m_out)
    );

    always #5 clk = ~clk;

    reg [DW-1:0] img [0:FRAMES*N-1];
    integer seed, f, i, fo, errors, n_out, frame_out;

    // Output capture and marker checks.
    initial begin
        errors = 0; n_out = 0; frame_out = 0;
        fo = $fopen(OUT_FILE, "w");
    end
    always @(posedge clk) if (m_valid) begin
        $fwrite(fo, "%h\n", m_out);
        if (m_sof !== ((n_out % N) == 0))     begin errors = errors + 1; $display("ERROR sof at output %0d", n_out); end
        if (m_eof !== ((n_out % N) == N - 1)) begin errors = errors + 1; $display("ERROR eof at output %0d", n_out); end
        if (m_eof) frame_out = frame_out + 1;
        n_out = n_out + 1;
    end

    initial begin
        seed = SEED;
        $readmemh(IN_FILE, img);
        repeat (3) @(posedge clk);
        rst_n <= 1'b1;
        @(posedge clk);
        for (f = 0; f < FRAMES; f = f + 1) begin
            i = 0;
            while (i < N) begin
                if (($random(seed) & 32'h7fffffff) % 100 >= GAP_PCT) begin
                    s_valid <= 1'b1;
                    s_sof   <= (i == 0);
                    s_data  <= img[f*N + i];
                    i = i + 1;
                end else begin
                    s_valid <= 1'b0;
                    s_sof   <= 1'b0;
                end
                @(posedge clk);
            end
            s_valid <= 1'b0; s_sof <= 1'b0;
            repeat (IMG_W + 2 + (($random(seed) & 32'h7fffffff) % 8)) @(posedge clk);
        end
        repeat (4 * IMG_W + 64) @(posedge clk);
        $fclose(fo);
        if (n_out != FRAMES * N) begin
            errors = errors + 1;
            $display("ERROR got %0d outputs, expected %0d", n_out, FRAMES * N);
        end
        if (errors == 0) $display("PASS: %0d frames, %0d outputs", frame_out, n_out);
        else             $display("FAIL: %0d errors", errors);
        $finish;
    end
endmodule

`default_nettype wire
