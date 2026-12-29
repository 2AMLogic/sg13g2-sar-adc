# rtl

Verilog sources.

| Path | What it is |
|---|---|
| `sar_ctrl.v` | The SAR controller (`N` bits, default 10): a sample phase of `SAMPLE_CYCLES` clocks (default 1), one trial cycle per bit MSB-first, and an end-of-conversion handshake. Synthesizable (Yosys); lint-clean under Verilator `-Wall`. |
| `models/comparator_ideal.v` | **Simulation only.** An ideal behavioral comparator -- zero offset unless `vofs` is set, no noise, no hysteresis, no delay -- used to close the loop in `verification/`. Its `real` ports are not synthesizable: a synthesis run must not read `rtl/models/`. |

The analog blocks the README names (CDAC, dynamic latch, sampling switches)
are not here; they are xschem schematics under `design/` and have not been
drawn yet.

## `sar_ctrl`

| Parameter | Default | Meaning |
|---|---|---|
| `N` | 10 | Resolution in bits, 2 to 32. |
| `SAMPLE_CYCLES` | 1 | Width of the sample window in clocks, an integer >= 1. |

A conversion is a fixed sequence of clock cycles after `start` is accepted
from idle (S = `SAMPLE_CYCLES`):

| Cycle | State | What happens |
|---|---|---|
| 0 .. S - 1 | `SAMPLE` | `sample_en` is high: the external S&H tracks the input, and holds it as the phase closes. |
| S .. S + N - 1 | `TRIAL` | `dac` carries the trial word -- decided bits above, a 1 in the bit under trial, 0 below. `cmp` is sampled at the end of the cycle and decides that bit (1 = keep). |
| S + N | `DONE` | `data` holds the result and `valid` is high until the consumer answers with `ready`. |

`sample_cnt` and `bit_idx` reset to 0. Both are loaded before every use, and a
zero reset lets the synthesized netlist be checked against this RTL
([`flow/README.md`](../flow/README.md)).

`sample_en` is a flip-flop output, high for exactly `SAMPLE_CYCLES` consecutive
clocks from the edge that accepts `start`; the edge that drops it opens the MSB
trial. So a conversion takes N + `SAMPLE_CYCLES` + 1 cycles with `ready` high,
and the comparator must settle within one clock period after `dac` changes.
`start` is a level, taken in idle only; `busy` is high from the sample phase
until the result is accepted. The sequence is not pipelined: `start` is taken
from idle only, and idle is reached one edge after the result is accepted, so
back-to-back conversions (`start` and `ready` held high) open a new sample every
N + `SAMPLE_CYCLES` + 2 cycles -- for N = 10, 13 at the default and 16 with
`SAMPLE_CYCLES = 4`. At the default, sustaining 10 MS/s therefore needs a
130 MHz clock, not the 120 MHz a bare N + 2 count suggests. That is a property
of this first cut, not a decision -- a sequence that gives each bit more cycles,
overlaps sampling with the trials, or takes `start` in the accepting cycle would
change it. The default is not a choice of clock allocation; an integrator picks
`SAMPLE_CYCLES`.

The sequence is verified by `verification/` against a Python reference model
of the same binary search.
