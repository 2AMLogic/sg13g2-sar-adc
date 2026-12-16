# verification

cocotb testbenches. Recorded results are append-only evidence; nothing has
been recorded yet, because the only design under test is the digital
controller.

| Path | What it is |
|---|---|
| `sar_ctrl_cocotb.py` | The cocotb tests for `rtl/sar_ctrl.v`. Not named `test_*.py` on purpose: the CI's stdlib `unittest discover` over `verification/` would import it and fail where cocotb is not installed. |
| `sar_ctrl_tb.v` | Toplevel: `sar_ctrl` closed around an ideal sample-and-hold, an ideal CDAC and `rtl/models/comparator_ideal.v`. `vin` is an unsigned 16-bit fixed-point input (65536 = VREF), so nothing here needs a real-valued signal. |
| `run.py` | The runner: builds with `iverilog -g2012`, runs cocotb, and turns the JUnit results into an exit status. |

## Running it

From the repository root:

```sh
python3 verification/run.py                  # build, run, exit 0 on success
python3 verification/run.py --verbose
python3 verification/run.py --require-tools  # a missing tool is exit 2, not a skip
```

Needs `iverilog` on `PATH` and cocotb (1.9 or 2.x) importable by the Python
that runs it. Without them the runner prints `SKIP: <reason>` and exits 0, so
a tool-free job can call it and stay green; `--require-tools` is for a job
that must actually run the regression. Build products go to
`verification/sim_build/` (git-ignored).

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
| `test_sample_phase_is_one_cycle_and_holds_the_input` | `sample_en` lasts exactly one cycle whatever the `start` timing; the input present as the phase closes is converted and nothing after it reaches the comparator. |
| `test_conversion_resolves_every_code_region` | Result equals the reference model for inputs across the whole code range, including both rails. |
| `test_valid_is_held_until_ready` | `valid` and `data` hold while `ready` is low, a `start` offered meanwhile is ignored, and the controller returns to idle once the result is taken. |
| `test_start_is_ignored_while_busy` | A `start` mid-conversion changes nothing and the conversion takes exactly N + 2 cycles. |
| `test_back_to_back_conversions_take_n_plus_3_cycles` | With `start` and `ready` held high, `sample_en` and `valid` each recur every N + 3 cycles (the sustained rate) and every result matches the reference model. |

Every test has a simulation timeout and bounded waits, so a controller that
never completes fails instead of hanging the simulator.

## Negative control

The testbench was checked against deliberately broken copies of the
controller (an LSB-first search, a two-cycle sample phase, `valid` that
ignores `ready`, a lost LSB decision, a `start` that restarts mid-conversion,
an off-by-one result): each makes the run exit 1 with the behavioural tests
failing; only the reset test is unaffected, as it should be. The mutation
copies are not kept in the tree.
