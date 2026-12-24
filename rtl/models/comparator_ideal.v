`default_nettype none
`timescale 1ns / 1ps
//------------------------------------------------------------------------------
// comparator_ideal: behavioral stand-in for the analog dynamic latch.
//
// SIMULATION ONLY -- `real` ports are not synthesizable; a synthesis run must
// not read this file (see rtl/README.md). The decision is combinational and
// ideal: zero offset unless `vofs` is set, no noise, no hysteresis, no
// metastability and no delay.
//------------------------------------------------------------------------------
module comparator_ideal #(
    parameter real vofs = 0.0          // input-referred offset, V
) (
    input  wire real vp,               // positive input, V
    input  wire real vn,               // negative input (the CDAC), V
    output wire       cmp              // 1 when vp > vn + vofs
);

    assign cmp = (vp > vn + vofs);

endmodule

`default_nettype wire
