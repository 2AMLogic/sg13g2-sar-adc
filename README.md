# sg13g2-sar-adc

A Charge-redistribution SAR ADC on the [IHP SG13G2](https://github.com/IHP-GmbH/IHP-Open-PDK) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — cocotb + Icarus and Yosys/OpenROAD on the digital side, xschem + ngspice
on the analog side.

It converts a differential analog input voltage into a 10-bit digital code at 10 MS/s and above using a MIM capacitive DAC with VCM-based switching, a dynamic latched comparator, bootstrapped sampling switches (a design target), and a synchronous SAR controller in `sg13g2_stdcell` on IHP SG13G2.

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
     estimate — the bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Specification phase: the target specification is partially ratified.** Scope
and derived rows are ratified; rows without evidence yet (performance, area,
reference drive, input range, acquisition settling, external clock time
error, digital timing) are design targets.
Nothing is designed yet, nothing has been taped out, and nothing has been
measured.

**SAR controller on gates (exploratory, pre-layout; no spec row or T1 item is
claimed).** `sar_ctrl` at `SAMPLE_CYCLES = 4` synthesizes to 157 `sg13g2_stdcell`
instances, 2614 um2 of cell area. The worst setup path is `bit_idx[2]` to
`data[2]`, with 4.20 ns slack on a 6.25 ns clock at the slow corner (no wire
load). Conditions, hold figures, equivalence and gate simulation are in
[`flow/README.md`](flow/README.md).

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

## Target specification (partially ratified — [DR-0001](spec/decision-records/DR-0001-target-spec.md))

| Parameter | Target | Stretch | Status |
|---|---|---|---|
| Supply (`VDD`, `sg13_lv` CMOS) | 1.2 V ± 10% (1.08 / 1.20 / 1.32 V) across `-40 °C` to `125 °C` | — | ratified |
| Resolution & input topology | 10-bit fully differential about `VCM = VREF/2` | — | ratified |
| Input range & sampling switches | Rail-to-rail (`±VREF`, each input from `VREFN` to `VREFP`) through bootstrapped input switches | — | design target |
| Reference levels (`VREFP`, `VREFN`, `VCM`) | `VREFN = 0 V`; `VREF = VREFP` = `VDD` nominal, ratiometric, `1.08 V ≤ VREF ≤ VDD`; `VCM = VREF/2` | — | ratified |
| Reference drive | effective source impedance ≤ 50 Ω (`VREFP`, `VREFN`) and ≤ 100 Ω (`VCM`), each pin bypassed with ≥ 10 nF | — | design target |
| Sampling rate (`f_S`) | ≥ 10 MS/s across all PVT corners | ≥ 25 MS/s at `tt`, 27 °C, 1.2 V | design target |
| Clock (`CLK`) | External, synchronous, 16 × `f_S` (160 MHz at 10 MS/s) | 400 MHz at 25 MS/s | ratified |
| External clock sampling-edge time error | ≤ 20 ps rms | ≤ 5 ps rms at 25 MS/s | design target |
| Dynamic performance (`ENOB` near Nyquist) | ≥ 9.0 bits (`SNDR ≥ 56.0 dB`) post-layout | ≥ 9.4 bits (`SNDR ≥ 58.35 dB`) | design target |
| Spurious-free dynamic range (`SFDR`) | ≥ 66 dBc | ≥ 72 dBc | design target |
| Static linearity (`DNL` / `INL`, 3σ mismatch) | `\|DNL\| < 0.75 LSB` (no missing codes), `\|INL\| < 1.0 LSB`, all at 99.73 % mismatch yield | `\|DNL\| < 0.5 LSB` | design target |
| Active power (`tt`, 10 MS/s, 1.2 V) | ≤ 1.2 mW | ≤ 0.6 mW | design target |
| Walden FoM (`FoM_W`) | ≤ 250 fJ/conv-step across all PVT corners | — | design target |
| Area | ≤ 0.08 mm² | ≤ 0.045 mm² | design target |
| Area efficiency (`AREA-EFF`) | Block: `bbox_tightness` = 1.0, dead margin ≤ 5 µm on every edge, largest empty region ≤ 10% of the block, `utilization` ≥ 0.40; digital partition `utilization` ≥ 0.70; `economy-review` verdict `pass` | — | design target |
| CDAC architecture & unit capacitor | MIM `cap_cmim`, 512 units per side, `C_u = 13.98 fF` nominal (3.0 µm square plate, 9.0 µm² floor), VCM-based merged-capacitor switching, bottom-plate sampling | — | ratified |
| Acquisition settling | The selected unit and any resize must settle a full-scale step to 0.5 LSB within four acquisition clocks across PVT, including both capacitor extremes at slow MOS, 125 °C, 1.08 V. | — | design target |
| Comparator topology | Dynamic latched (StrongARM class) | — | ratified |
| Comparator noise & decision time | Input-referred noise ≤ 0.50 mV rms and decision ≤ 1.7 ns at 0.1 mV overdrive, both at every PVT point | ≤ 0.30 mV rms | design target |
| Digital controller & PDN | `sg13g2_stdcell` RTL flow (`klt synthesize`, `klt place-and-route`); every P&R request carries `power: {preset: sg13g2}` with the library declared tapless (`tapcell: null`) | — | ratified |
| Digital timing | setup and hold slack ≥ 0 at 160 MHz on all three library corners | 400 MHz | design target |
| PVT corner set | Analog: 5 MOS process × 3 temperature (`-40` / `27` / `125 °C`) × 3 supply = 45 points at `cap_typ` and `res_typ`; digital STA: the three `sg13g2_stdcell` library corners; statistical rows: mismatch Monte Carlo at every analog point with `cap_typ_mismatch` and `res_typ_mismatch` | — | ratified |

These are targets, not results; nothing here has been measured. A `design
target` row is proposed, not ratified, until a `sim/` record backs it. Its
`ENOB` is graded at −1 dBFS with an ideal clock, `SFDR` counts every spur
including harmonics, the linearity values are 3σ mismatch bounds rather than
datasheet limits (no missing codes carries the same yield qualifier), and area
is a bounding box, to be compared with other footprints on that basis, not with
active core area. The 10 MS/s rate is a target across all PVT corners; the
25 MS/s stretch is at nominal only. An integrator supplies three low-impedance
reference pins and a clock at 16 × the sample rate. The integration budget
allocates ≤ 20 ps rms of sampling-edge time error to that external source.
The power and `FoM_W` rows exclude the external reference drivers and clock
source, so budget both when quoting system power. DR-0001 records the
efficiency gap to published 130 nm SAR cores. The rows,
their test conditions, external models and corner matrix are defined in
[`spec/target-spec.md`](spec/target-spec.md), partially ratified by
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
spec/          spec + decision records
verification/  cocotb testbenches
WORK_LOG.md    merged PRs and closed issues, newest first (maintained by the Guide role)
WORK_PLAN.md   backlog snapshot from GitHub label state (maintained by the Guide role)
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
