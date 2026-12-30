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
side, 160 MHz. Method, limits and coverage:
[`sim/comparator-reuse/`](../../sim/comparator-reuse/README.md), record
[`20261230-partial`](../../sim/comparator-reuse/records/20261230-partial/record.md).
The sibling's `ss_125c_1.32v` point was reproduced first
(1.243794 ns against 1.24379 ns).

**The 45-point grids are incomplete** (8 to 22 points each). That is enough to
reject, because both bounds must hold at every point and each already fails at
some. It is not enough to state a worst case: every range below covers only the
points run.

| Requirement (draft, PR #5) | Schematic | Extracted | Gap |
|---|---|---|---|
| Noise ≤ 0.50 mV rms | 1.19 to 1.37 mV (8 points: 7 `ss`, 1 `tt`) | not run | at least 2.7× at the worst point run |
| Decision ≤ 1.7 ns at 0.1 mV | 0.98 to 1.37 ns on 22 grid points (no `tt`, no `ss` below 1.32 V); **1.86 ns** at `ss_-40c_1.08v` (single probe) | 2.43 to 3.01 ns at the 7 ladder points that resolved; 7 did not resolve | schematic: +0.16 ns at least; extracted: up to +1.31 ns or no decision |
| Kickback (no bound) | differential peak 0.29 to 0.50 mV, common-mode 3.4 to 4.8 mV | differential peak up to 0.49 mV, common-mode up to 4.4 mV | not graded |

The extracted netlist also takes more than 1.7 ns at **50 mV** overdrive at 10
of the 14 points run (up to 2.74 ns).

**Noise is rerun, not reused.** The sibling's record uses a fixed 0.6 V common
mode, ideal voltage sources and its own strobe timing; here the common mode
follows `VDD/2`, the inputs are 7.16 pF nodes and the strobe is 160 MHz. The
rerun (1.19 to 1.37 mV) agrees with the sibling's records (1.305 mV grid mean,
1.773 mV worst point), so DR-0001 section 4's noise argument holds at these
conditions. Both use the same injected noise density from a reduced sub-model,
not device noise, so they are not independent estimates of that density.

**Decision time.** DR-0001 section 4 did not reject on decision time. These
runs add that the schematic misses 1.7 ns at the slow, cold, low-supply point,
and that the extracted netlist misses it by more.

**Kickback and its effect.** With ideal array capacitors the differential
disturbance during a decision (up to 0.50 mV, about 0.2 LSB) is larger than the
0.1 mV test overdrive but is included in the decision-time result, and less
than 0.001 mV of it remains before the next strobe. CDAC switch resistance and
reference impedance are not modelled, so settling inside a real array is open.

**Offset (deferred row, not graded).** The extracted netlist's trip point is
−0.68 to −0.48 mV at the 7 bracketed points (about 0.2 to 0.3 LSB). This is
systematic only; no mismatch was run.

## Consequences

- The next comparator work is a new design against the noise and decision-time
  targets, at higher input-stage gm or with a preamplifier. Nothing here shows
  that either target can be met together with the power row.
- Remaining before this record can be ratified: the points not run (issue #43
  asks for all 45), with `sim/comparator-reuse/`'s committed requests.
- If the specification changes on ratification, rerun.
