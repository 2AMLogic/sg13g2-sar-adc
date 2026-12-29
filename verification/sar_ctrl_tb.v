`timescale 1ns / 1ps
//------------------------------------------------------------------------------
// sar_ctrl_tb: cocotb toplevel for the rtl/sar_ctrl.v regression.
//
// Closes the loop around the controller with ideal behavioral blocks so the
// digital sequence -- sample phase, MSB-first bit cycling, end-of-conversion
// handshake -- is verified on its own:
//
//   vin        input sample as an unsigned 16-bit fixed-point number,
//              65536 = VREF. cocotb drives this; nothing here needs a real.
//   S&H        captures `vin` as the sample phase closes (`sample_en`).
//   CDAC       vn = dac * LSB, the trial word as an analog voltage.
//   comparator rtl/models/comparator_ideal.v, zero offset.
//
// With GATE_NETLIST defined (verification/run.py --netlist), u_dut is the
// synthesized netlist, which has its parameters already fixed.
//------------------------------------------------------------------------------
module sar_ctrl_tb #(
    parameter integer SAMPLE_CYCLES = 1     // set by verification/run.py
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        start,
    input  wire        ready,
    input  wire [15:0] vin,
    output wire [9:0]  data,
    output wire        valid,
    output wire        busy,
    output wire        sample_en,
    output wire [9:0]  dac
);

    localparam integer N   = 10;
    localparam real    LSB = 1.0 / 1024.0;    // VREF = 1.0 V

    reg [15:0] vin_s = 16'd0;

    // Count signal edges so cocotb can detect glitches between settled reads.
    reg [31:0] sample_rises;
    reg [31:0] sample_falls;

    always @(posedge sample_en or negedge rst_n) begin
        if (!rst_n)
            sample_rises <= 0;
        else
            sample_rises <= sample_rises + 1'b1;
    end

    always @(negedge sample_en or negedge rst_n) begin
        if (!rst_n)
            sample_falls <= 0;
        else
            sample_falls <= sample_falls + 1'b1;
    end

    always @(posedge clk) begin
        if (sample_en) begin
            vin_s <= vin;
        end
    end

    real vp, vn;

    always @* begin
        vp = vin_s / 65536.0;
        vn = dac * LSB;
    end

    wire cmp;

    comparator_ideal u_cmp (
        .vp  (vp),
        .vn  (vn),
        .cmp (cmp)
    );

`ifdef GATE_NETLIST
    sar_ctrl u_dut (
`else
    sar_ctrl #(
        .N             (N),
        .SAMPLE_CYCLES (SAMPLE_CYCLES)
    ) u_dut (
`endif
        .clk       (clk),
        .rst_n     (rst_n),
        .start     (start),
        .ready     (ready),
        .cmp       (cmp),
        .dac       (dac),
        .data      (data),
        .valid     (valid),
        .busy      (busy),
        .sample_en (sample_en)
    );

endmodule
