# sg13g2-sar-adc

A Charge-redistribution SAR ADC on the [IHP SG13G2](https://github.com/IHP-GmbH/IHP-Open-PDK) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — cocotb + Icarus and Yosys/OpenROAD on the digital side, xschem + ngspice
on the analog side.

It converts a differential analog input voltage into a 10-bit digital code at MS/s rates using a MIM/MOM binary-weighted capacitive DAC, a dynamic latched comparator, bootstrapped sampling switches, and SAR control logic on IHP SG13G2.

## Status

```
Area (measured, post-layout): not yet measured
Design stage: spec
```

<!-- The two fields above are correct as they stand for a repo where nothing is
     built yet, so there is nothing to fill in here — only to keep current. They
     are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate — the ratified bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Just opened, specification phase.** Nothing is designed yet, nothing has been
taped out, and nothing has been measured.

**SAR controller on gates (exploratory, pre-layout; no spec row or T1 item is
claimed).** `sar_ctrl` at `SAMPLE_CYCLES = 4` synthesizes to 157 `sg13g2_stdcell`
instances, 2614 um2 of cell area. The worst setup path is `bit_idx[2]` to
`data[2]`, with 4.20 ns slack on a 6.25 ns clock at the slow corner (no wire
load). Conditions, hold figures, equivalence and gate simulation are in
[`flow/README.md`](flow/README.md).

**Not being built yet:**
- **Digital background calibration or decimation filtering.** Raw Nyquist-rate SAR core with deterministic binary/split-capacitor switching; foreground trim or redundancy is only added if `IHP-Open-PDK` capacitor mismatch Monte Carlo proves 10-bit DNL/INL requires it.
- **Integrated reference buffer LDO.** Expects clean `VREF` / `VCM` supply pins with specified source impedance.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13G2, not just this repo.

## Target specification (DRAFT — engineering to ratify, see issue #1)

| Parameter | Target | Stretch |
|---|---|---|
| Supply (`VDD`, `sg13_lv` CMOS) | 1.2 V ± 10% across `-40 °C` to `125 °C` | — |
| Resolution & input topology | 10-bit fully differential rail-to-rail (`±VREF`) | — |
| Sampling rate (`f_S`) | ≥ 10 MS/s across all PVT corners | ≥ 25 MS/s |
| Dynamic performance (`ENOB` near Nyquist) | ≥ 9.0 bits (`SNDR ≥ 56.0 dB`) post-layout | ≥ 9.4 bits |
| Spurious-free dynamic range (`SFDR`) | ≥ 66 dB | ≥ 72 dB |
| Static linearity (`DNL` / `INL`, 3σ mismatch) | `|DNL| < 0.75 LSB` (no missing codes), `|INL| < 1.0 LSB` | `|DNL| < 0.5 LSB` |
| Active power (`tt`, 10 MS/s, 1.2 V) | ≤ 1.2 mW (FoM_W ≤ 250 fJ/conv-step) | ≤ 0.6 mW |
| Area | ≤ 0.08 mm² | ≤ 0.045 mm² |

Issue #1 takes this target spec through review. A separate EE reviewer and a
separate market reviewer, neither the author of the PR or of the design, read centrally pinned
instructions and record their reviews against the PR's current head; the
operator then ratifies, and the `2am/ratification` status turns green. The
review instructions are not stored in this repo, and a new push to the PR
starts the reviews over.

## Repo layout

```
design/        schematics (xschem)
flow/          synthesis + place-and-route (Yosys, OpenROAD)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
rtl/           Verilog sources
scripts/       repo-hygiene checks + their unit tests (stdlib only)
signoff/       T1 signoff block manifest (graded by `klt signoff`)
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
verification/  cocotb testbenches
WORK_LOG.md    merged PRs and closed issues, newest first (maintained by the Guide role)
WORK_PLAN.md   backlog snapshot from GitHub label state (maintained by the Guide role)
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
