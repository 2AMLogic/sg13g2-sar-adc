# sg13g2-sar-adc — target specification

**Status: PARTIALLY RATIFIED
([DR-0001](decision-records/DR-0001-target-spec.md) via #1).** The `Status`
column of the target table says which rows are which.

- **`ratified`** — scope and derived rows: binding. Design, simulation and
  layout may lock to them. The status covers the `Target` column only: no
  `Stretch` entry is ratified, and no feasible timing budget for the 25 MS/s
  stretch exists yet (see *Timing* below).
- **`design target`** — rows whose bound has no evidence behind it yet
  (performance, area, reference drive, input range and switches, acquisition
  settling, external clock time error, digital timing): proposed, not ratified. Design works
  toward the stated value under the test conditions below and may not loosen
  it to make a result pass. A later decision record ratifies such a row once
  a `sim/` record backs it.

A ratified row that proves unmeetable is superseded by a new decision record,
never edited or relaxed to make a result pass.

These are **targets, not results**. Nothing in this block has been designed,
laid out or measured yet; the only evidence behind the numbers is the public
record the decision record cites (published designs, vendor datasheets, the
PDK's own models) and the reproducible arithmetic in
[`dr-0001-support/`](dr-0001-support/calc.py).

## Conventions

| Term | Definition |
|---|---|
| `VREF` | `VREFP − VREFN`, with `VREFN = 0 V`, so `VREF = VREFP`. Nominal `VREF = VDD = 1.2 V`, ratiometric: every LSB-referred row scales with `VREF`. Rows are graded at `VREF = VDD`; the noise budget holds for `1.08 V ≤ VREF ≤ VDD`. |
| `VCM` | `VREF/2` (`0.6 V` nominal): the common mode of both inputs and of the comparator. |
| `LSB` | Differential `2·VREF / 2^10` = `2.34375 mV` at `VREF = 1.2 V` (`2.109375 mV` at `1.08 V`, `2.578125 mV` at `1.32 V`). |
| `SNDR`, `SFDR`, `ENOB` | IEEE Std 1241-2010 definitions; `ENOB = (SNDR − 1.76) / 6.02`. |
| `DNL_k`, `INL_k` | From the 1023 transition levels `T_1 … T_1023`, `DNL_k = (T_{k+1} − T_k)/Q − 1` (`k = 1 … 1022`) and `INL_k = (T_k − (a + kQ))/Q` in LSB, where `a + kQ` is the least-squares best-fit line through the measured levels. Every code's interval must have positive-width overlap with the differential input range `[−VREF, +VREF]`. For interior code `k` this requires `max(T_k, −VREF) < min(T_{k+1}, +VREF)`. The rails require `T_1 > −VREF` (code 0) and `T_1023 < +VREF` (code 1023). DNL and INL use the unclipped transition levels. |
| `3σ` (statistical rows) | Yield of 99.73 %: the 99.73rd percentile of the per-draw maximum over all codes lies inside the bound. |
| `FoM_W` | Walden figure of merit `P / (2^ENOB · f_S)` in fJ per conversion step. |
| Power `P` | `VDD` times the average `VDD` supply current with the clock running and the dynamic-row stimulus (a −1 dBFS sine, see *Dynamic rows*); the external reference and clock sources are not part of `P`. |
| Area | Bounding-box area of the committed top-level block, pad and seal ring excluded (`klt economy` → `bbox_area_mm2`). |

## Target table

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

## Test conditions and external models

Every row is graded with the block driven exactly as described here; a bench
that departs from one of these conditions is a characterization record, not
evidence for the row.

**Reference and supply network (external).** The impedance and bypass numbers
in this paragraph are proposed, not ratified: no charge or droop analysis of
each rail derives them yet. Each of `VREFP`, `VREFN` and `VCM` is driven by a
Thevenin source whose impedance in the switching band (100 kHz to 320 MHz) is
at most the Reference drive row's bound, with ≥ 10 nF at
the pin. `VREFN = 0 V`, `VREFP ≤ VDD` and `VCM = VREF/2` within ± 50 mV. `VDD` comes from a source of ≤ 3 Ω in the switching band with
≥ 40 nF at the pin; on-die decoupling is a later decision record.
To validate reference drive, record the peak deviation from the Thevenin
voltage at each of the three reference pins during acquisition and conversion.
Use those pin waveforms when grading the dynamic and linearity rows.

**Input drive (external).** Differential source, ≤ 100 Ω in series with each
of `VINP` and `VINN`, common mode `VCM` ± 50 mV, each input inside
`[VREFN, VREFP]`. The nominal array contributes `512 · C_u = 7.16 pF` per
side. Include switch and routing parasitics in the total track load used
for the acquisition check below.

**Clock (external).** Full-swing `VDD`/`VSS` CMOS clock, duty cycle 45–55 %,
edges ≤ 2 ns. The jitter bound is on the
time error of the sampling edge, not on period jitter. It is graded on one
quantity: the rms deviation of 4096 consecutive sampling instants (the one
clock edge in 16 that samples) from their best-fit uniform `f_S` grid.
Budget ≤ 20 ps rms for the external source (≤ 5 ps at stretch).
A phase-noise spectrum of the `f_CLK` clock is an estimate of that quantity,
and qualifies as evidence only if it reproduces the 16 × sampling: integrate
from `f_S / 4096` (2.44 kHz at 10 MS/s, 6.10 kHz at 25 MS/s) to `f_CLK / 2`
(80 MHz, 200 MHz), fold every offset above `f_S / 2` to its alias, add folded
random noise in power, and add spurs synchronous with `f_S` (including those
that alias onto each other or to `f_S / 2`) as time errors at their actual
phase at the sampling edge. An estimate without those phases does not qualify.
This allocation is a design target pending closure of the dynamic noise
budget. The block's own `ENOB` evidence uses an ideal clock. The integrator
accounts for the source's contribution to sampling error separately.

**Output load (external).** `DOUT[9:0]` and `EOC` are `VDD`/`VSS` CMOS
outputs loaded with ≤ 20 fF per pin.

**Dynamic rows (`ENOB`, `SFDR`, and with them the rate, power and `FoM_W`
rows).** Post-layout: the netlist extracted from the committed block layout
(`klt pex`) with the routed controller placed, including top-plate, routing and
digital-to-analog coupling parasitics, at every analog PVT point. The
extracted controller drives the CDAC and switches throughout the record.
A run of the extracted analog partition alone, or with behavioural SAR
decisions, is partial coverage and not evidence for these rows. Stimulus: a differential sine at `f_in = (2047/4096) · f_S` (bin 2047,
coprime with the record length) and −1 dBFS. Record: 4096 consecutive output
codes after at least 512 discarded conversions, rectangular window (coherent
sampling, window `none`). Noise: device thermal noise enabled through
ngspice transient-noise sources, ≥ 3 seeded runs per point, each run's seed
and run count recorded; `ENOB` is graded at each point on the mean `SNDR` of
the runs. `SFDR` is reported in dBc for every run using that run's largest
spur, including harmonics, and is graded at each point on the smallest of
those values. Every seed and its `SFDR` is retained; no run is dropped or
replaced. Report the clock condition with `ENOB`.

**Comparator noise and decision time.** The comparator is
extracted from its committed layout (`klt pex`) and simulated with both
inputs driven from `VCM` through the selected CDAC's per-side capacitance
(7.16 pF nominal for the 3.0 µm unit, to AC ground), its outputs loaded by
the controller's input pins (or ≥ 20 fF each), and `CLK`-derived strobes at
160 MHz with edges ≤ 100 ps. Both bounds hold at each of the 45 analog PVT
points.

- *Noise:* ngspice transient-noise sources in every device. At ≥ 9
  differential input levels spanning at least ± 2 σ around the trip point,
  ≥ 1000 decisions per level; a Gaussian cumulative distribution is fitted to
  the fraction of `1` decisions, and its standard deviation is the
  input-referred noise. Seeds, decision counts and the noise bandwidth of the
  sources are recorded. The negative control is the same bench with noise
  disabled, which must give a step.
- *Decision time:* noise disabled, ± 0.1 mV differential overdrive measured
  from the point's own trip point, both polarities; time from the 50 % point
  of the strobe edge to the differential output reaching `VDD/2`. The worse
  polarity is graded.

**Static linearity rows (`DNL`, `INL`).** The 1023 transition levels are
found by bisection on the differential input over `−VREF` to `+VREF` at each
analog PVT point, without noise, trim or calibration, on the schematic netlist
and again post-layout. A transition with no crossing strictly inside that range
is unobserved and leaves at least one code unreachable. Record its index and
side, passing `-inf` (below) or `inf` (above) in its place, never a rail
voltage. A model draw's level outside the range is unobserved too. Record every
code with no positive-width overlap with that range as missing. Grade levels with
`analyze_ramp(levels, 10, line="best_fit", input_range=(-VREF, VREF))`.
A sweep or draw with any unobserved transition has no `max|DNL|` or `max|INL|`
and fails both linearity rows.
Use the same least-squares fit for every mismatch draw. The
deterministic sweep is repeated at the capacitor process corners `cap_bcs`
and `cap_wcs` at each row's binding point.

**Statistical basis of the linearity rows.** Monte Carlo over the PDK's
per-instance mismatch models (`capacitors_mod_mismatch.lib` through
`cap_typ_mismatch`, `sg13g2_moslv_mod_mismatch.lib` through
`mos_<corner>_mismatch`), at every analog PVT point: ≥ 2000 draws per point
on a CDAC error model calibrated against the transistor-level netlist, and
≥ 200 transistor-level draws per point at the nine major-carry transitions
(`reduced-code-set-major-carry`) and at the rail transitions `T_1` and
`T_1023`. Each draw's transition levels, in the model too, include its offset
and gain error, which affect code reachability within the input range.
Seeds are recorded. The negative control uses the same seeds with mismatch
disabled (`mm_ok=0`, non-mismatch model sections), which must show zero spread.
Draws with an unobserved transition
stay in the total draw count and rank above every finite maximum. The `INL`
row passes at a point when the 99.73rd percentile of the per-draw `max|INL|`
is inside its bound. The
`DNL` row passes when at least 99.73 % of draws have both `max|DNL|` inside
its bound and no missing code, rail codes included. Report the percentile of
each all-code maximum, the number of draws passing each row (and, for `DNL`,
the number with a missing code), the number with an unobserved transition and
the total draw count at each point. A percentile that falls on an unobserved
draw is reported as unobserved.

**Schedule condition.** The controller is instantiated with
`SAMPLE_CYCLES = 4`; with `start` and `ready` held high a conversion then takes
16 clocks (4 sample, 10 bit trials, 1 result, 1 idle).

**Rate and clock rows.** `f_S = 10 MS/s` with the 16 × clock is met at a PVT
point when the `ENOB`, `SFDR`, `DNL` and `INL` rows all pass at that point at
that rate. The digital partition additionally closes timing (`klt sta`,
setup and hold slack ≥ 0) at 160 MHz, with `pdk.cell_library` set to
`sg13g2_stdcell` and `pdk.corner` set to each of `typ_1p20V_25C`,
`slow_1p08V_125C` and `fast_1p32V_m40C`.

**Power and `FoM_W` rows.** Average `VDD` current over ≥ 2048 conversions
with the dynamic-row stimulus: at `tt` / 27 °C / 1.2 V for the power target,
and at every analog PVT point, with that point's measured `ENOB`, for
`FoM_W`. Report core power at its stated operating point and identify the
point with the largest `FoM_W`. Alongside core power, report the charge
supplied and absorbed per conversion at each reference and clock pin and
the average power delivered by each external source under its stated model.
A system power figure also needs the losses of the actual drivers.

**Area rows.** `klt economy` on the committed top-level GDS. `AREA-EFF` is
checked with `klt economy --area-eff-require-bbox-tightness
--area-eff-max-dead-margin-um 5 --area-eff-max-empty-region-fraction 0.10
--area-eff-min-utilization 0.40`, the digital partition's floor with
`--area-eff-min-utilization 0.70` on its own placed-and-routed block, and an
`economy-review` verdict of `pass`.
Label the measured footprint as bounding-box area when comparing with
published active-core areas.

## Corner matrix

| Axis | Values | Source |
|---|---|---|
| Process (MOS) | `tt`, `ss`, `ff`, `sf`, `fs` | `cornerMOSlv.lib` sections `mos_*` |
| Temperature | `-40`, `27`, `125 °C` (`27 °C` is the models' `TNOM`) | analog grid; the `sg13g2_stdcell` libraries are characterised at `-40`, `25`, `125 °C` |
| Supply | `1.08`, `1.20`, `1.32 V` | ± 10 % of the 1.2 V `sg13_lv` core; matches the library corners `1p08V`, `1p20V`, `1p32V` |
| Capacitor process | `cap_typ`, `cap_bcs` (0.9 ×), `cap_wcs` (1.1 ×) | `cornerCAP.lib`; ± 10 % on the area term at each row's binding point |
| Resistor process | `res_typ` at every analog point | `cornerRES.lib` |
| Mismatch | `mos_<corner>_mismatch`, `cap_typ_mismatch`, `res_typ_mismatch` | the statistical rows, at every analog point |
| Harness selection | `spec_pvt` (45-point grid), `spec_mc` (statistical rows) | [`sim/harness/corners.py`](../sim/harness/corners.py); the generic `ff` / `ss` corners also skew the passives |
| Digital STA (`klt sta` selectors) | `typ_1p20V_25C`, `slow_1p08V_125C`, `fast_1p32V_m40C` | `libs.ref/sg13g2_stdcell/lib` Liberty file suffixes. The corresponding LibreLane `STA_CORNERS` aliases in `libs.tech/librelane/config.tcl` use a `nom_` prefix. |

The analog grid is 5 × 3 × 3 = 45 points. Its binding points are, per row:
`ss` / `125 °C` / `1.08 V` for settling-limited rows (rate, `ENOB`, `SFDR`),
`ff` / `-40 °C` / `1.32 V` for power, and the mismatch Monte Carlo at every
point for `DNL` / `INL`.

## Architecture bound by this specification

- **CDAC.** Two 512-unit `cap_cmim` arrays (Metal5 bottom plate, TopMetal1
  top plate), `C_u = 13.98 fF` nominal from a 3.0 µm × 3.0 µm plate. The plate
  area floor is `9.0 µm²`. Apply the acquisition check below to the selected
  unit and repeat it before adopting any resize (the bound is the
  *Acquisition settling* design target: not yet ratified, not to be loosened).
  A size that misses the window is ineligible under this schedule. Lowering
  the area floor requires a new decision record.
- **Sampling sequence and aperture.** Each side's 512 units, dummy included,
  share one top-plate node, which is a comparator input. While `sample_en` is
  high (track), a clamp switch holds both top-plate nodes at `VCM` and the
  bottom plates of the `VINP` side and the `VINN` side connect to `VINP` and
  `VINN`. The `CLK` edge that drops `sample_en` starts this order, each step
  non-overlapping with the next:
  1. Both top-plate clamps open together. This is the sampling instant (the
     aperture): the top-plate charge is fixed here.
  2. The bottom plates disconnect from `VINP` and `VINN`.
  3. The bottom plates connect to `VCM`.
  Steps 2 and 3 and the first trial's settling share the first trial clock.
  The switch design has to demonstrate that they fit.
- **Latch-output mapping.** With `C` the array capacitance per side, `C_p` the
  top-node parasitic (taken equal on both sides) and `k = C / (C + C_p)`,
  charge conservation after step 3 gives
  `V_top,p − V_top,n = −k (VINP − VINN)`, where `V_top,p` is the top node of
  the `VINP` side. The controller keeps a bit when `cmp = 1`, so the
  comparator and its output logic give **`cmp = 1` when `V_top,n > V_top,p`**
  (`V_top,p` on the latch's inverting sense). A positive differential input
  therefore keeps the MSB and a negative one clears it. The circuit bench
  checks both signs.
- **Controller-to-CDAC decode.** In
  the first trial (`dac = 10'b1000000000`), all bottom plates are at `VCM`
  and the comparison is at midscale. The nine switchable groups on each side
  contain 256, 128, 64, 32, 16, 8, 4, 2 and 1 units. One dummy stays at
  `VCM` throughout the trials, giving 511 switched units plus one dummy.
  In each trial the lowest set bit of `dac` marks the bit under test.
  For trial bit `j = 8 … 0`, steer the group of `2^j` units to opposite
  reference rails on the two sides. A 1 in the preceding decision
  `dac[j+1]` connects the `VINP` side to `VREFP` and the `VINN` side to
  `VREFN`, raising the input-referred trial threshold by `2^j` LSB. A 0
  swaps the rails and lowers it by the same amount. The decided `dac[9]` steers
  the 256-unit group on trial 8. Previously steered groups hold their rails,
  smaller groups wait at `VCM`, and the last comparison completes the code.
  The complementary moves preserve the nominal comparator common mode.
- **Comparator.** A dynamic latched comparator of the StrongARM class,
  designed for this block (see the decision record for why the sibling
  comparator's netlist is not adopted as-is).
- **Controller.** Synchronous, clocked by the external 16 × `CLK`: 4 clocks
  sample, 10 bit trials, 2 clocks output and reset
  ([`rtl/sar_ctrl.v`](../rtl/sar_ctrl.v) with `SAMPLE_CYCLES = 4`). RTL, synthesized with
  Yosys and placed and routed with OpenROAD through `klt`, in
  `sg13g2_stdcell`.
- **Digital PDN plan (acceptance criteria for T1 item 11, digital partition).**
  `sg13g2_stdcell` ships no tap or endcap cells (IHP's own LibreLane
  configuration says so and sets `FP_TAPCELL_DIST 0`), so the plan is the
  library's own grid, not a tap insertion: Metal1 follow-pin rails 0.44 µm
  wide; TopMetal1 vertical straps and TopMetal2 horizontal straps, 2.2 µm
  wide, 75.6 µm pitch, 4.0 µm spacing, 13.6 µm offset (`power.preset:
  sg13g2`); fillers `sg13g2_fill_1` and `sg13g2_fill_2`; antenna diode
  `sg13g2_antennanp`; `tapcell: null` declared, so the response must read
  `power.pdn: true` and `power.tapless: true` with a null tap master. The
  three gates that make the PDN evidence, in order: `power.pdn: true` in the
  P&R response; `status: match` **and** `power_connectivity.status: match`
  from `klt lvs` against a `gate-level-verilog` reference; and a `klt erc`
  supply-spec run declaring both `VDD` and `VSS` as `kind: supply`. Include
  Metal1 through Metal5, TopMetal1 and TopMetal2 in the ERC stackup and
  connect adjacent metals with Via1 through Via4, TopVia1 and TopVia2.
  Declare the supply labels and the actual well and substrate tie geometry.
  Require `erc_status: clean`, one
  electrical island per supply and zero `erc.missing_tie` findings, with
  `erc.net_connectivity` for both supplies and `erc.missing_tie` for every
  expected tie listed in `erc_coverage.checked`.
  The straps keep the MIM clearance
  (`MIM.e`, 0.60 µm) from the CDAC: the digital partition's PDN stays inside
  the digital region. Wells and substrate in the analog partition are tied
  by drawn geometry declared in the same ERC spec's `ties[]`.
  Item 11 closes only on the measured artifacts: the routed grid and its
  supply-aware LVS and ERC results.

## Budgets behind the rows

All arithmetic is reproduced by `python3 spec/dr-0001-support/calc.py`.

**Noise (sets `ENOB`).** The budget is taken where the row is graded: a
−1 dBFS sine (322.7 LSB rms) and the lowest reference, `VREF = 1.08 V`, where
an LSB is `2.109 mV`. There `SNDR ≥ 56.0 dB` allows noise plus distortion
beyond quantization of `σ_total ≤ 0.422 LSB = 0.89 mV rms`. The array's
differential `kT/C` noise takes `0.019 LSB` of it. An equal three-way split
of the rest would give `0.244 LSB` each to the comparator, clock jitter, and
reference noise plus distortion; the stated bounds are tighter than that
on the first two. The comparator noise and external clock time-error
allocations are both design targets.

| Term | Target | Stretch (58.35 dB, 25 MS/s) |
|---|---|---|
| Total allowed | 0.422 LSB | 0.263 LSB |
| `kT/C` | 0.019 LSB | 0.019 LSB |
| Comparator | 0.50 mV = 0.237 LSB | 0.30 mV = 0.142 LSB |
| Clock time error | 20 ps = 0.203 LSB | 5 ps = 0.127 LSB |
| Left for reference noise plus distortion | 0.284 LSB | 0.180 LSB |
| of which one spur at the `SFDR` value | 0.162 LSB | 0.081 LSB |
| leaving, for reference noise and other distortion | 0.233 LSB = 0.49 mV | 0.161 LSB = 0.34 mV |

The array sits 172 × above its `kT/C` floor, so matching, not noise, sizes
`C_u`.

**Linearity (sets `C_u`).** The PDK model gives `σ(ΔC/C) = A_C / √A` with
`A_C = 1.0 %·µm` for `cap_cmim`; a simulator probe reproduces that constant
([`cmim_mismatch_probe.py`](dr-0001-support/cmim_mismatch_probe.py)). The
differential error averages two independent 512-unit arrays, so the largest
per-transition `σ(DNL)` is `√(511/2) · σ_u = 16.0 σ_u` in differential LSB
(Monte Carlo: the 99.73rd percentile of the per-draw maximum is `48.7 σ_u`
for `DNL` and `54.7 σ_u` for `INL`). The `DNL` row's `0.75 LSB` is budgeted
as `0.50 LSB` of mismatch and `0.25 LSB` of systematic terms (incomplete
settling, charge-injection residual, comparator loading); the `INL` row as
`0.70 LSB` and `0.30 LSB`. At `C_u = 13.98 fF` (`σ_u = 0.333 %`) mismatch
alone reaches `0.16 LSB` (`DNL`) and `0.18 LSB` (`INL`); at a 2 × derated
constant of `2.0 %·µm`, the margin this specification keeps for the routing
asymmetry the model cannot see, it reaches `0.32 LSB` and `0.36 LSB`. Mismatch
alone would allow a plate of about 2.0 µm (`0.49` / `0.55 LSB` derated); the
3.0 µm floor is a deliberate margin above that, not the mismatch minimum. The
stretch `DNL` row, with the same systematic share, closes at 3.0 µm on the
PDK constant only.

**Power.** At `C_u = 13.98 fF` and `VREF = 1.2 V` the ideal MCS array
requires 3.43 pJ per conversion from the references (`170.2 · C_u · VREF²`),
or 34 µW at 10 MS/s. Budget that load on the external drivers. The core's
`VDD` power target is 1.2 mW at nominal conditions. At `ENOB = 9.0` and
10 MS/s the `FoM_W` limit corresponds to 1.28 mW and applies at every corner.

**Timing.** A bit trial is
6.25 ns. Settling to 0.5 LSB in half of it needs `R_eff ≤ 115 Ω` for the
3.58 pF MSB block; the comparator is allowed ≤ 1.7 ns at 0.1 mV overdrive (a
design target, see DR-0001 §4 for the two sibling campaigns that bracket
it); the logic has ≥ 1.42 ns at 50 % duty if that target is met. The 115 Ω
figure budgets the MSB settling path for the nominal unit. Recalculate it
for the selected 256-unit load when resizing the array. The three external
reference pins each need their own drive and bypass analysis.

**Acquisition (design target).** No switch or CDAC netlist exists, so the
figures below are allocations and arithmetic, not a measurement of switch
resistance, parasitic loading or available track time. At 10 MS/s the four sample clocks give `t_track = 25 ns`.
A full-scale step must settle to 0.5 differential LSB by the sampling edge.
For a single-pole track path the residual fraction is `exp(−t_track / RC)`,
so `(R_source + R_on + R_wire) · C_in ≤ t_track / ln(2048)` (about 3.279 ns).
At the 100 Ω source limit, allocate at most 300 Ω per side to the switch
and series wiring over input and PVT. That
allocation includes the top-plate clamp, which is in series with each side's
track path. Reserve 0.30 pF per side for switch
and routing capacitance. These allocations await device sizing and extraction.
The 400 Ω path permits 8.197 pF total per side.

At `mos_ss` / 125 °C / 1.08 V with `cap_wcs`, the 3.0 µm plate contributes
`9 × 1.65 + 12 × 0.04 = 15.33 fF` at 27 °C. Only the area term scales.
The `cmim_core` temperature factor is `1 + 3.6e-6 × 98 + 2e-9 × 98²`.
The 512 units therefore load each side by 7.852 pF at 125 °C. Including
0.30 pF gives 8.152 pF, 24.862 ns to settle and 0.479 LSB residual at 25 ns.
At 300 Ω the parasitic ceiling is 0.345 pF, leaving 45 fF above the allocation.
At 0.30 pF the switch and wiring resistance ceiling is 302.22 Ω. Spending
both ceilings together exceeds the window.

For the selected unit and every resize, compute
`C_in = 512 · C_u(corner, temperature) + C_parasitic` per side and check the
joint RC limit with the maximum source resistance and worst on-path resistance
over the input swing, including wiring. Verify full-scale steps in both
directions at the sampling edge on the schematic and again with extracted
parasitics. Run all 45
`spec_pvt` points plus `spec_acquisition` (`cap_bcs` and `cap_wcs` at
`mos_ss` / 125 °C / 1.08 V with `res_typ`). Use the actual switch model and
available track time including clock and switch delays. Require ≤ 0.5 LSB
differential error at every point. The single-pole estimate leaves only
0.138 ns for lost track time at the allocated limits.

At a 12 × clock the ten trials and two handshake cycles use the entire
schedule. Even one recovered cycle would provide only 8.33 ns of track time.
The 25 MS/s stretch gives 10 ns against 21.8 ns for the nominal array alone
at 400 Ω. A 2.5 ns trial leaves −0.45 ns for logic after settling and a
1.7 ns decision. The stretch remains proposed.

## Deferred rows — named, not specified

Offset error, gain error, comparator offset and kickback, absolute maximum
ratings, ESD and latch-up, on-die supply and reference decoupling, and a
serial interface are **not** rows of this specification. Each needs its own
decision record before it is claimed; none may be inferred from the rows
above. The no-missing-codes condition of the `DNL` row does constrain offset
and gain error at the two ends of the range (each rail transition must stay
inside `±VREF`), without specifying either as a row. The rail-to-rail input range and the bootstrapped switches are therefore a
design target: ratifying them needs the terminal-pair voltage extrema against
applicable limits and acquisition settling across input and PVT. At `VDD = 1.32 V`
the boosted gate can reach `VIN + VDD = 2.64 V`. A grounded body would
then see 2.64 V gate-to-body. Record signed terminal differences for every
device through startup, tracking, turn-off and conversion. Check the LV
model's documented 1.5 V drain-source maximum and the six 1.6 V safe
operating area parameters in DR-0001 §3. The bootstrap still needs
reliability evidence across input and PVT.

## Reproducing the numbers

```
python3 spec/dr-0001-support/calc.py                      # every derived figure above
python3 spec/dr-0001-support/cmim_mismatch_probe.py "$PDK_ROOT/ihp-sg13g2"   # PDK cap_cmim mismatch constant (one ngspice run per setting)
```
