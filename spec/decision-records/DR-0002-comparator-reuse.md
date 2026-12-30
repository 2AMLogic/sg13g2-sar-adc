# DR-0002: Sibling comparator — adopt, adapt or design new

- **Status**: proposed
- **Date**: 2026-12-30
- **Decided by**: Builder agent, issue #43
- **Supersedes**: none
- **Related**: #43, #1, pull request #5 (draft specification and DR-0001, not
  ratified; this number assumes that record keeps DR-0001)

## Proposed decision

**Design new.** Do not use the `2AMLogic/sg13g2-comparator` netlist as this
ADC's comparator. Keep its StrongARM topology as the starting point and its
bench methods. This changes and claims no specification row, and neither bound
below is relaxed.

"Adapt" is not proposed: the noise gap is too large to expect resizing alone to
close it. DR-0001 section 4 (pull request #5) records that the sibling's own
noise study found no measured candidate reaching 1.0 mV rms.

## Evidence

Run on `design/comparator.spice` and `layout/comparator/comparator.pex.spice`
at commit `2722e6182f2d` (`reuse.lock.json`), at `VCM = VDD/2`, 7.16 pF per
side, 160 MHz, over all 45 points. Method, limits and coverage:
[`sim/comparator-reuse/`](../../sim/comparator-reuse/README.md), records
[`20261230-partial`](../../sim/comparator-reuse/records/20261230-partial/record.md)
and
[`20261230-complete`](../../sim/comparator-reuse/records/20261230-complete/record.md).
The sibling's `ss_125c_1.32v` point was reproduced first
(1.243794 ns against 1.24379 ns).

| Requirement (draft, PR #5) | Schematic | Extracted | Gap |
|---|---|---|---|
| Noise ≤ 0.50 mV rms | 1.13 to 1.51 mV (45 points) | not run | 2.3× at the best point, 3.0× at the worst |
| Decision ≤ 1.7 ns at 0.1 mV | 0.89 to 1.86 ns (45 points); over at 2: `ss_-40c_1.08v`, `ss_27c_1.08v` (1.7004 ns) | 2.14 to 3.01 ns at the 20 ladder points that resolve; 25 do not resolve | schematic: up to +0.16 ns; extracted: up to +1.31 ns or no decision |
| Kickback (no bound) | differential peak 0.27 to 0.50 mV, common-mode 2.8 to 4.9 mV | differential peak up to 0.51 mV, common-mode up to 4.4 mV | not graded |

The extracted netlist also takes more than 1.7 ns at **50 mV** overdrive at 37
of the 44 points that resolve there (up to 2.94 ns); `ss_-40c_1.08v` does not
resolve even at 50 mV.

**Noise is rerun, not reused.** The sibling's record uses a fixed 0.6 V common
mode, ideal voltage sources and its own strobe timing; here the common mode
follows `VDD/2`, the inputs are 7.16 pF nodes and the strobe is 160 MHz. The
rerun (1.13 to 1.51 mV, mean 1.32 mV) agrees with the sibling's records (1.305 mV grid mean,
1.773 mV worst point), so DR-0001 section 4's noise argument holds at these
conditions. Both use the same injected noise density from a reduced sub-model,
not device noise, so they are not independent estimates of that density.

**Decision time.** DR-0001 section 4 did not reject on decision time. These
runs add that the schematic misses 1.7 ns at two slow-corner, low-supply points,
and that the extracted netlist misses it by more.

**Kickback and its effect.** With ideal array capacitors the differential
disturbance during a decision (up to 0.50 mV, about 0.2 LSB) is larger than the
0.1 mV test overdrive but is included in the decision-time result, and less
than 0.001 mV of it remains before the next strobe. CDAC switch resistance and
reference impedance are not modelled, so settling inside a real array is open.

**Offset (deferred row, not graded).** The extracted netlist's trip point is
−0.68 to −0.40 mV at the 20 bracketed points (about 0.2 to 0.3 LSB). This is
systematic only; no mismatch was run.

## Consequences

- The next comparator work is a new design against the noise and decision-time
  targets, at higher input-stage gm or with a preamplifier. Nothing here shows
  that either target can be met together with the power row.
- Method gaps that bear on any later use of these numbers: noise is injected,
  run on the schematic only, with 100 strobes per level where PR #5 asks for
  1000; the extracted netlist has no noise result.
- If the specification changes on ratification, rerun.
