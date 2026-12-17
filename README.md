# sg13g2-sar-adc

A Charge-redistribution SAR ADC on the [IHP SG13G2](https://github.com/IHP-GmbH/IHP-Open-PDK) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — cocotb + Icarus and Yosys/OpenROAD on the digital side, xschem + ngspice
on the analog side.

It converts a differential analog input voltage into a 10-bit digital code at 10 MS/s and above using a MIM capacitive DAC with VCM-based switching, a dynamic latched comparator, bootstrapped sampling switches, and a synchronous SAR controller in `sg13g2_stdcell` on IHP SG13G2.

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

**Specification phase: the target specification is ratified.** Nothing is
designed yet, nothing has been taped out, and nothing has been measured.

**Not being built yet:**
- **Digital background calibration or decimation filtering.** Raw Nyquist-rate SAR core with deterministic VCM-based merged-capacitor switching; foreground trim or redundancy is only added if `IHP-Open-PDK` capacitor mismatch Monte Carlo proves 10-bit DNL/INL requires it.
- **Integrated reference buffers.** Expects clean `VREFP` / `VREFN` / `VCM` reference pins with the source impedance the specification states.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13G2, not just this repo.

## Target specification (ratified — [DR-0001](spec/decision-records/DR-0001-target-spec.md))

| Parameter | Target | Stretch |
|---|---|---|
| Supply (`VDD`, `sg13_lv` CMOS) | 1.2 V ± 10% (1.08 / 1.20 / 1.32 V) across `-40 °C` to `125 °C` | — |
| Resolution & input topology | 10-bit fully differential rail-to-rail (`±VREF`) about `VCM = VREF/2` | — |
| Reference (`VREFP`, `VREFN`, `VCM`) | `VREF = VDD` nominal, ratiometric, `VREFP ≤ VDD`; effective source impedance ≤ 50 Ω (`VREFP`, `VREFN`) and ≤ 100 Ω (`VCM`), each pin bypassed with ≥ 10 nF | — |
| Sampling rate (`f_S`) | ≥ 10 MS/s across all PVT corners | ≥ 25 MS/s at `tt`, 27 °C, 1.2 V |
| Clock (`CLK`) | External, synchronous, 16 × `f_S` (160 MHz at 10 MS/s); aperture jitter ≤ 25 ps rms | 400 MHz at 25 MS/s |
| Dynamic performance (`ENOB` near Nyquist) | ≥ 9.0 bits (`SNDR ≥ 56.0 dB`) post-layout | ≥ 9.4 bits (`SNDR ≥ 58.35 dB`) |
| Spurious-free dynamic range (`SFDR`) | ≥ 66 dB | ≥ 72 dB |
| Static linearity (`DNL` / `INL`, 3σ mismatch) | `\|DNL\| < 0.75 LSB` (no missing codes), `\|INL\| < 1.0 LSB` | `\|DNL\| < 0.5 LSB` |
| Active power (`tt`, 10 MS/s, 1.2 V) | ≤ 1.2 mW | ≤ 0.6 mW |
| Walden FoM (`FoM_W`) | ≤ 250 fJ/conv-step across all PVT corners | — |
| Area | ≤ 0.08 mm² | ≤ 0.045 mm² |
| Area efficiency (`AREA-EFF`) | Block: `bbox_tightness` = 1.0, dead margin ≤ 5 µm on every edge, largest empty region ≤ 10% of the block, `utilization` ≥ 0.40; digital partition `utilization` ≥ 0.70; `economy-review` verdict `pass` | — |
| CDAC architecture & unit capacitor | MIM `cap_cmim`, 512 units per side, `C_u = 13.98 fF` nominal (3.0 µm square plate, 9.0 µm²), VCM-based merged-capacitor switching, bottom-plate sampling, bootstrapped input switches | — |
| Comparator | Dynamic latched (StrongARM class); input-referred noise ≤ 0.67 mV rms; decision ≤ 1.7 ns at 0.1 mV overdrive at every PVT point | ≤ 0.45 mV rms |
| Digital controller & PDN | `sg13g2_stdcell` RTL flow (`klt synthesize`, `klt place-and-route`); every P&R request carries `power: {preset: sg13g2}` with the library declared tapless (`tapcell: null`); setup and hold slack ≥ 0 at 160 MHz on all three library corners | 400 MHz |
| PVT corner set | Analog: 5 process × 3 temperature (`-40` / `27` / `125 °C`) × 3 supply = 45 points; digital STA: the three `sg13g2_stdcell` library corners; statistical rows: mismatch Monte Carlo at every analog point | — |

These are targets, not results; nothing here has been measured. The rows,
their test conditions, external models and corner matrix are defined in
[`spec/target-spec.md`](spec/target-spec.md), ratified by
[DR-0001](spec/decision-records/DR-0001-target-spec.md) against the public
record, the PDK's own models and reproducible arithmetic
([`spec/dr-0001-support/`](spec/dr-0001-support/calc.py)). Ratification
follows `CLAUDE.md`: a separate EE reviewer and a separate market reviewer,
neither the author of the PR or of the design, read centrally pinned
instructions and record their reviews against the PR's head; the operator
then ratifies, and the `2am/ratification` status turns green before that
head is merged. A new push to the PR starts the reviews over. The review
instructions are not stored in this repo. A row changes only through a new
decision record; agents do not relax the ratified spec to make a result
pass.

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
