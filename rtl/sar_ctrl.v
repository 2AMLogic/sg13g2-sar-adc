`default_nettype none
`timescale 1ns / 1ps
//------------------------------------------------------------------------------
// sar_ctrl: successive-approximation (SAR) controller for an N-bit ADC.
//
// One conversion runs a fixed sequence of clock cycles, all driven from clk:
//
//   cycle     state    what happens
//   ------    -----    ---------------------------------------------------------
//   0..S-1    SAMPLE   `start` was accepted in IDLE; `sample_en` is high for
//                       these S = SAMPLE_CYCLES cycles so the external switch /
//                       S&H can track the input.
//   S..S+N-1  TRIAL    `dac` carries the trial word, MSB first: the bits
//                       already decided, a 1 in the bit under trial and 0
//                       below it. `cmp` is sampled at the end of the cycle
//                       and decides that bit (1 = keep).
//   S+N       DONE     `data` holds the result and `valid` is high until the
//                       consumer answers with `ready`.
//
// So a conversion takes N+SAMPLE_CYCLES+1 cycles when `ready` is high. With
// `start` and `ready` held high, `sample_en` recurs every N+SAMPLE_CYCLES+2
// cycles (`start` is only taken from IDLE). The comparator must be settled
// within one clock period after `dac` changes. `sample_en` is a flip-flop
// output, high without a break for the whole window; the edge that drops it
// opens the MSB trial.
//
//   clk        __/^\__/^\__/^\__/^\__ ...
//   start      ___/^^^\____________________      sampled in IDLE only
//   sample_en  _____/^^^\___________________     exactly SAMPLE_CYCLES cycles
//   dac        --------< N trial words  ><code>  MSB first
//   cmp        -----------< decisions >--------  sampled at each trial's end
//   valid      ________________________/^^^\___  held while ready is low
//   busy       ____/^^^^^^^^^^^^^^^^^^^^^^^^^\__
//------------------------------------------------------------------------------
module sar_ctrl #(
    parameter integer N = 10,           // resolution, 2 <= N <= 32
    parameter integer SAMPLE_CYCLES = 1 // sample window in clocks, >= 1
) (
    input  wire         clk,
    input  wire         rst_n,          // asynchronous, active low
    input  wire         start,          // begin a conversion (level, taken in IDLE)
    input  wire         ready,          // consumer accepts the result
    input  wire         cmp,            // comparator decision: 1 = input above DAC
    output reg  [N-1:0] dac,            // trial word driving the CDAC
    output reg  [N-1:0] data,           // conversion result
    output reg          valid,          // end of conversion: `data` is valid
    output wire         busy,           // a conversion is in progress
    output reg          sample_en       // sample phase: the S&H tracks the input
);

    localparam [1:0] IDLE   = 2'd0,
                     SAMPLE = 2'd1,
                     TRIAL  = 2'd2,
                     DONE   = 2'd3;

    localparam integer     IDX_W   = $clog2(N);     // bits needed to number a bit
    localparam [IDX_W-1:0]  MSB_IDX = N[IDX_W-1:0] - 1'b1;
    localparam [N-1:0]      ONE     = {{(N-1){1'b0}}, 1'b1};
    localparam integer     CNT_W   = (SAMPLE_CYCLES > 1) ? $clog2(SAMPLE_CYCLES) : 1;
    localparam [CNT_W-1:0] CNT_LOAD = SAMPLE_CYCLES[CNT_W-1:0] - 1'b1;

    reg [1:0]        state;
    reg [IDX_W-1:0]  bit_idx;        // bit under trial, N-1 down to 0
    reg [CNT_W-1:0]  sample_cnt;     // sample cycles left after this one

    wire [N-1:0] mask = ONE << bit_idx;

    assign busy = (state != IDLE);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state      <= IDLE;
            // Both are loaded before every use, so the reset value is free.
            // It is zero so that synthesis, on a library whose flip-flops only
            // reset to 0, stores neither inverted and equivalence checking can
            // pair each register with the RTL by name.
            bit_idx    <= {IDX_W{1'b0}};
            sample_cnt <= {CNT_W{1'b0}};
            dac        <= {N{1'b0}};
            data       <= {N{1'b0}};
            valid      <= 1'b0;
            sample_en  <= 1'b0;
        end else begin
            case (state)
                IDLE: begin
                    valid <= 1'b0;
                    if (start) begin
                        state      <= SAMPLE;
                        sample_en  <= 1'b1;
                        sample_cnt <= CNT_LOAD;
                    end
                end

                SAMPLE: begin
                    if (sample_cnt == {CNT_W{1'b0}}) begin
                        state     <= TRIAL;
                        bit_idx   <= MSB_IDX;
                        dac       <= ONE << MSB_IDX;
                        sample_en <= 1'b0;
                    end else begin
                        sample_cnt <= sample_cnt - 1'b1;
                    end
                end

                TRIAL: begin
                    dac[bit_idx] <= cmp;
                    if (bit_idx == 0) begin
                        data  <= cmp ? dac : (dac & ~mask);
                        valid <= 1'b1;
                        state <= DONE;
                    end else begin
                        bit_idx          <= bit_idx - 1'b1;
                        dac[bit_idx - 1] <= 1'b1;
                    end
                end

                DONE: begin
                    if (ready) begin
                        valid <= 1'b0;
                        state <= IDLE;
                    end
                end

                default: begin
                    state     <= IDLE;
                    sample_en <= 1'b0;
                end
            endcase
        end
    end

endmodule

`default_nettype wire
