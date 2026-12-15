# rtl

Verilog sources.

| Path | What it is |
|---|---|
| `sar_ctrl.v` | The SAR controller (`N` bits, default 10): one sample phase, one trial cycle per bit MSB-first, and an end-of-conversion handshake. Synthesizable (Yosys); lint-clean under Verilator `-Wall`. |
| `models/comparator_ideal.v` | **Simulation only.** An ideal behavioral comparator -- zero offset unless `vofs` is set, no noise, no hysteresis, no delay -- used to close the loop in `verification/`. Its `real` ports are not synthesizable: a synthesis run must not read `rtl/models/`. |

The analog blocks the README names (CDAC, dynamic latch, sampling switches)
are not here; they are xschem schematics under `design/` and have not been
drawn yet.

## `sar_ctrl`

A conversion is a fixed sequence of clock cycles after `start` is accepted
from idle:

| Cycle | State | What happens |
|---|---|---|
| 0 | `SAMPLE` | `sample_en` is high: the external S&H tracks the input, and holds it as the phase closes. |
| 1 .. N | `TRIAL` | `dac` carries the trial word -- decided bits above, a 1 in the bit under trial, 0 below. `cmp` is sampled at the end of the cycle and decides that bit (1 = keep). |
| N + 1 | `DONE` | `data` holds the result and `valid` is high until the consumer answers with `ready`. |

So a conversion takes N + 2 cycles with `ready` high, and the comparator must
settle within one clock period after `dac` changes. `start` is a level,
taken in idle only; `busy` is high from the sample phase until the result is
accepted. The sequence is not pipelined: at the README's 10 MS/s target one
conversion per 12 cycles implies a 120 MHz clock. That is a property of this
first cut, not a decision -- a sequence that gives each bit more cycles, or
overlaps sampling with the trials, would change it.

The sequence is verified by `verification/` against a Python reference model
of the same binary search.
