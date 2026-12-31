# Work Log

Chronological record of merged PRs and closed issues, maintained by the Guide role.
Newest entries first, grouped by date.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

## Archives

_None yet._

## Entries

### 2026-12-30

- **PR #55**: Complete the sibling-comparator grids to 45 points (#43)
- **PR #54**: Test the sibling comparator at ADC conditions and propose a new design (partial grids)
- **PR #53**: Complete the 45-point bootstrapped-switch PVT grid (#47)
- **Issue #43** (closed): Test the sibling comparator at the ADC's operating conditions and decide whether to reuse it
- **Issue #42** (closed): Design the bootstrapped input switch and measure its distortion
- **Issue #47** (closed): Run the remaining 7 PVT points of the bootstrapped-switch bench

### 2026-12-29

- **PR #48**: Bootstrapped input switch and distortion bench (exploratory, 38/45 corners)
- **PR #46**: Add CDAC array netlist generator and mismatch linearity estimate
- **PR #44**: Synthesize the SAR controller and rerun its tests on the gates
- **Issue #41** (closed): Build the capacitor DAC netlist and estimate its linearity from mismatch
- **Issue #40** (closed): Synthesize the SAR controller and rerun its tests on the gates

### 2026-12-28

- **PR #37**: sar_ctrl: make the sample-phase length a parameter (default 1 clock)
- **Issue #36** (closed): sar_ctrl: make the sample-phase length a parameter (default 1 clock)

### 2026-12-25

- **PR #33**: sim: add a seeded Monte Carlo runner that records seeds and draw count
- **PR #31**: ci: run the SAR controller regression and its negative controls
- **Issue #28** (closed): Add a seeded Monte Carlo runner to sim/harness that records seeds and draw count
- **Issue #29** (closed): Run the SAR controller cocotb regression in CI and commit its broken-controller negative controls

### 2026-12-21

- **PR #23**: test: add a MIM capacitance smoke for the capacitor corners
- **PR #18**: feat: add a strict upper bound (exclusive_max) to grader limits
- **PR #19**: fix: never record a testbench whose manifest is disposable
- **Issue #16** (closed): Verify MIM capacitor corners with a capacitance-sensitive PDK smoke test
- **Issue #21** (closed): Track the upstream capability needed for mixed-signal T1 item 7
- **Issue #15** (closed): Support strict upper bounds when grading ADC linearity
- **Issue #17** (closed): Keep smoke-pdk runs out of the append-only ADC evidence records
- **PR #14**: docs: write the roadmap
- **Issue #20** (closed): tb.json corner-matrix checks support inclusive bounds only (no strict upper bound)

### 2026-12-17

- **PR #12**: Bump Repo Skills 0.29.15 -> 0.29.20
- **PR #11**: refactor: consolidate sim/harness finite-number validation
- **Issue #10** (closed): Consolidate repeated finite-number validation in sim/harness

### 2026-12-16

- **PR #7**: feat: wire SG13G2 harness, FFT and DNL/INL graders, SAR cocotb testbench
- **PR #6**: chore: add T1 signoff manifest, CI workflow and repo-hygiene guard
- **Issue #3** (closed): Bootstrap block-specific simulation and verification harness extensions
- **Issue #2** (closed): Bootstrap T1 item 10 signoff manifest and CI workflow
