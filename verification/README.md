# verification

cocotb testbenches. Recorded results are append-only evidence; nothing has
been recorded yet, because the only design under test is the digital
controller.

| Path | What it is |
|---|---|
| `sar_ctrl_cocotb.py` | The cocotb tests for `rtl/sar_ctrl.v`. Not named `test_*.py` on purpose: the CI's stdlib `unittest discover` over `verification/` would import it and fail where cocotb is not installed. |
| `sar_ctrl_tb.v` | Toplevel: `sar_ctrl` closed around an ideal sample-and-hold, an ideal CDAC and `rtl/models/comparator_ideal.v`. `vin` is an unsigned 16-bit fixed-point input (65536 = VREF), so nothing here needs a real-valued signal. |
| `run.py` | The runner: builds with `iverilog -g2012`, runs cocotb, and turns the JUnit results into an exit status. |
| `negative_controls.py` | Runs the regression against broken copies of the controller and requires each to fail. |
| `test_negative_controls.py` | Tool-free unit tests: every fault still applies to the RTL, and only a failing test counts as a catch. |

## Running it

From the repository root:

```sh
python3 verification/run.py                  # build, run, exit 0 on success
python3 verification/run.py --verbose
python3 verification/run.py --require-tools  # a missing tool is exit 2, not a skip
```

One command runs the whole regression twice, at `SAMPLE_CYCLES = 1` and at
`SAMPLE_CYCLES = 4`, and exits 0 only if both pass. The testbench is told which
value was asked for via the simulator argument `+SAR_SAMPLE_CYCLES=<value>`
and checks the observed window against it, so a build that silently kept the
default fails.

Needs `iverilog` on `PATH` and cocotb (1.9 or 2.x) importable by the Python
that runs it. Without them the runner prints `SKIP: <reason>` and exits 0, so
a tool-free job can call it and stay green; `--require-tools` is for a job
that must actually run the regression. Build products go to
`verification/sim_build/sample<SAMPLE_CYCLES>/` (git-ignored).

Exit status: 0 every test passed; 1 a test failed, errored or was skipped, or
the build or simulator failed. The count is taken from the `<testcase>`
elements of the results file, not from the suite's attributes (cocotb 1.x
does not write them).

The same regression also runs from the unit suite as
`sim/tests/test_smoke.py::TestDigitalSmoke`, which skips with the reason when
a tool is missing.

## What the tests pin down

Each test checks the digital sequence on its own, with the analog parts
replaced by ideal models, against `reference_sar()` -- a Python model of the
same binary search with the same comparator rule, so a disagreement is an RTL
fault and not a modelling difference.

| Test | Checks |
|---|---|
| `test_reset_leaves_controller_idle` | After reset: idle, no `valid`, no trial word, and no trial opens on its own. |
| `test_bit_cycling_is_msb_first` | The ten trial words equal the reference model, and each has only its decided bits and its trial bit set. |
| `test_sample_window_width_and_held_input` | `sample_en` lasts exactly `SAMPLE_CYCLES` consecutive cycles whatever the `start` timing; no trial opens inside the window and the MSB trial opens as it drops; the input present as the phase closes is converted and nothing after it reaches the comparator. |
| `test_conversion_resolves_every_code_region` | Result equals the reference model for inputs across the whole code range, including both rails. |
| `test_valid_is_held_until_ready` | `valid` and `data` hold while `ready` is low, a `start` offered meanwhile is ignored, and the controller returns to idle once the result is taken. |
| `test_start_is_ignored_while_busy` | A `start` during the sample window or the trials changes nothing and the conversion takes exactly N + `SAMPLE_CYCLES` + 1 cycles. |
| `test_back_to_back_sample_interval` | With `start` and `ready` held high, each window has exactly one rise and one fall `SAMPLE_CYCLES` clocks apart. `sample_en` and `valid` each recur every N + `SAMPLE_CYCLES` + 2 cycles (13 and 16), and only the input present as each window closes is converted. |

Every test has a simulation timeout and bounded waits, so a controller that
never completes fails instead of hanging the simulator.

## Negative controls

```sh
python3 verification/negative_controls.py
```

At each `SAMPLE_CYCLES` value this runs the unmodified controller, which must
pass, and then one broken copy per fault. A fault is caught only if the build and the simulator succeed, all
tests report with none skipped, and the test named below *fails*. A compile or
simulator error is not a catch. Other tests may fail too.

| Fault | Test that must fail |
|---|---|
| `lsb_first_search` | `test_bit_cycling_is_msb_first` |
| `sample_window_one_cycle_long` | `test_sample_window_width_and_held_input` |
| `sample_window_glitches` (at 4 only) | `test_back_to_back_sample_interval` |
| `sample_window_ignores_parameter` (at 4 only) | `test_sample_window_width_and_held_input` |
| `sample_window_one_cycle_short` (at 4 only) | `test_sample_window_width_and_held_input` |
| `valid_ignores_ready` | `test_valid_is_held_until_ready` |
| `lost_lsb_decision` | `test_conversion_resolves_every_code_region` |
| `start_restarts_mid_conversion` | `test_start_is_ignored_while_busy` |
| `off_by_one_result` | `test_conversion_resolves_every_code_region` |

The faults are text replacements in `negative_controls.py`, applied to a copy
under `verification/sim_build/controls/`; `rtl/sar_ctrl.v` is not written. When
the RTL changes so that a fragment no longer occurs exactly once, the control
fails and the fault has to be rewritten against the new RTL.

Exit status: 0 all caught; 1 otherwise; 2 a tool is missing. There is no skip
mode.

## The same tests on the gates

```sh
python3 verification/run.py --netlist flow/sar_ctrl_synth.v
python3 verification/negative_controls.py --netlist flow/sar_ctrl_synth.v
```

`--netlist` replaces `rtl/sar_ctrl.v` with a synthesized netlist and the
`sg13g2_stdcell` models from `$PDK_ROOT` (default `~/share/pdk`), and runs all
the tests at `SAMPLE_CYCLES = 4`, the only value the netlist has. Simulation is
zero-delay. Missing models are treated like a missing tool.

The controls cut one output loose in the netlist and tie it low. The copy still
compiles, and the named test must fail.

| Netlist fault | Test that must fail |
|---|---|
| `netlist_result_lsb_stuck_low` | `test_conversion_resolves_every_code_region` |
| `netlist_sample_en_stuck_low` | `test_sample_window_width_and_held_input` |

## CI

The `rtl` job in `.github/workflows/ci.yml` installs Icarus Verilog and a
pinned cocotb, then runs `run.py --require-tools` and `negative_controls.py`
with a conflicting inherited `SAR_SAMPLE_CYCLES=1` to exercise the runner's
per-build expectation at width 4.
A CI run is not recorded evidence.
