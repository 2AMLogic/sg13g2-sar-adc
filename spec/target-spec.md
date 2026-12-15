# sg13g2-sar-adc — target specification

**Status: RATIFIED (2026-12-15, [DR-0001](decision-records/DR-0001-target-spec.md)
via #1).** Every row of the target table is binding: design, simulation and
layout may lock to it. A row that proves unmeetable is superseded by a new
decision record, never edited or relaxed to make a result pass.

These are **targets, not results**. Nothing in this block has been designed,
laid out or measured yet; the only evidence behind the numbers is the public
record the decision record cites (published designs, vendor datasheets, the
PDK's own models) and the reproducible arithmetic in
[`dr-0001-support/`](dr-0001-support/calc.py).

## Conventions

| Term | Definition |
|---|---|
| `VREF` | `VREFP − VREFN`. Nominal `VREF = VDD = 1.2 V`, ratiometric: every LSB-referred row scales with `VREF`. |
| `VCM` | `VREF/2` (`0.6 V` nominal): the common mode of both inputs and of the comparator. |
| `LSB` | Differential `2·VREF / 2^10` = `2.34375 mV` at `VREF = 1.2 V` (`2.109375 mV` at `1.08 V`, `2.578125 mV` at `1.32 V`). |
| `SNDR`, `SFDR`, `ENOB` | IEEE Std 1241-2010 definitions; `ENOB = (SNDR − 1.76) / 6.02`. |
| `DNL_k`, `INL_k` | From the 1023 transition levels `T_1 … T_1023`: `DNL_k = (T_{k+1} − T_k)/Q − 1` and `INL_k = T_k − L(T_k)`, where `L` is the least-squares best-fit line through the measured levels and `Q` its slope. No missing codes ⇔ `DNL_k > −1 LSB` for every `k`. |
| `3σ` (statistical rows) | Yield of 99.73 %: the 99.73rd percentile of the per-draw maximum over all codes lies inside the bound. |
| `FoM_W` | Walden figure of merit `P / (2^ENOB · f_S)` in fJ per conversion step. |
| Power `P` | `VDD` times the average `VDD` supply current with the clock running and a full-scale input; the external reference and clock sources are not part of `P`. |
| Area | Bounding-box area of the committed top-level block, pad and seal ring excluded (`klt economy` → `bbox_area_mm2`). |

## Target table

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

## Test conditions and external models

Every row is graded with the block driven exactly as described here; a bench
that departs from one of these conditions is a characterization record, not
evidence for the row.

**Reference and supply network (external).** Each of `VREFP`, `VREFN` and
`VCM` is driven by a Thevenin source whose impedance in the switching band
(100 kHz to 320 MHz) is at most the Reference row's bound, with ≥ 10 nF at
the pin. `0 V ≤ VREFN < VCM < VREFP ≤ VDD` and `VCM = (VREFP + VREFN)/2`
within ± 50 mV. `VDD` comes from a source of ≤ 3 Ω in the switching band with
≥ 40 nF at the pin; on-die decoupling is a later decision record.

**Input drive (external).** Differential source, ≤ 100 Ω in series with each
of `VINP` and `VINN`, common mode `VCM` ± 50 mV, each input inside
`[VREFN, VREFP]`. The load it sees is the CDAC itself: `C_in = 7.16 pF` per
side in track mode (`512 · C_u`).

**Clock (external).** Full-swing `VDD`/`VSS` CMOS clock, duty cycle 45–55 %,
edges ≤ 2 ns, period jitter ≤ 25 ps rms. The block's own evidence is taken
with an ideal clock; the jitter term is the integrator's share of the noise
budget (below) and is not measured by the block.

**Output load (external).** `DOUT[9:0]` and `EOC` are `VDD`/`VSS` CMOS
outputs loaded with ≤ 20 fF per pin.

**Dynamic rows (`ENOB`, `SFDR`, and with them the rate, power and `FoM_W`
rows).** Post-layout: the netlist extracted from the committed layout
(`klt pex`), including top-plate and routing parasitics, at every analog PVT
point. Stimulus: a differential sine at `f_in = (2047/4096) · f_S` (bin 2047,
coprime with the record length) and −1 dBFS. Record: 4096 consecutive output
codes after at least 512 discarded conversions, rectangular window (coherent
sampling, window `none`). Noise: device thermal noise enabled through
ngspice transient-noise sources, ≥ 3 seeded runs per point, each run's seed
and run count recorded; the row is graded on the mean `SNDR` of the runs.

**Static linearity rows (`DNL`, `INL`).** The 1023 transition levels are
found by bisection on the input at each analog PVT point, without noise,
trim or calibration, on the schematic netlist and again post-layout. The
deterministic sweep is repeated at the capacitor process corners `cap_bcs`
and `cap_wcs` at each row's binding point.

**Statistical basis of the linearity rows.** Monte Carlo over the PDK's
per-instance mismatch models (`capacitors_mod_mismatch.lib` through
`cap_typ_mismatch`, `sg13g2_moslv_mod_mismatch.lib` through
`mos_<corner>_mismatch`), at every analog PVT point: ≥ 2000 draws per point
on a CDAC error model calibrated against the transistor-level netlist, and
≥ 200 transistor-level draws per point at the nine major-carry transitions
(`reduced-code-set-major-carry`). Seeds are recorded; the negative control
is the same seeds with mismatch disabled (`mm_ok=0`, non-mismatch model
sections), which must show zero spread. A row passes at a point when the
99.73rd percentile of the per-draw `max|DNL|` (resp. `max|INL|`) is inside
the bound.

**Rate and clock rows.** `f_S = 10 MS/s` with the 16 × clock is met at a PVT
point when the `ENOB`, `SFDR`, `DNL` and `INL` rows all pass at that point at
that rate. The digital partition additionally closes timing (`klt sta`,
setup and hold slack ≥ 0) at 160 MHz on `nom_typ_1p20V_25C`,
`nom_slow_1p08V_125C` and `nom_fast_1p32V_m40C`.

**Power and `FoM_W` rows.** Average `VDD` current over ≥ 2048 conversions
with the dynamic-row stimulus: at `tt` / 27 °C / 1.2 V for the power target,
and at every analog PVT point, with that point's measured `ENOB`, for
`FoM_W`.

**Area rows.** `klt economy` on the committed top-level GDS. `AREA-EFF` is
checked with `klt economy --area-eff-require-bbox-tightness
--area-eff-max-dead-margin-um 5 --area-eff-max-empty-region-fraction 0.10
--area-eff-min-utilization 0.40`, the digital partition's floor with
`--area-eff-min-utilization 0.70` on its own placed-and-routed block, and an
`economy-review` verdict of `pass`.

## Corner matrix

| Axis | Values | Source |
|---|---|---|
| Process (MOS) | `tt`, `ss`, `ff`, `sf`, `fs` | `cornerMOSlv.lib` sections `mos_*` |
| Temperature | `-40`, `27`, `125 °C` (`27 °C` is the models' `TNOM`) | analog grid; the `sg13g2_stdcell` libraries are characterised at `-40`, `25`, `125 °C` |
| Supply | `1.08`, `1.20`, `1.32 V` | ± 10 % of the 1.2 V `sg13_lv` core; matches the library corners `1p08V`, `1p20V`, `1p32V` |
| Capacitor process | `cap_typ`, `cap_bcs` (0.9 ×), `cap_wcs` (1.1 ×) | `cornerCAP.lib`; the ± 10 % corners at each row's binding point |
| Mismatch | `mos_<corner>_mismatch` + `cap_typ_mismatch` | the statistical rows, at every analog point |
| Digital STA | `nom_typ_1p20V_25C`, `nom_slow_1p08V_125C`, `nom_fast_1p32V_m40C` | `libs.tech/librelane/config.tcl` `STA_CORNERS` |

The analog grid is 5 × 3 × 3 = 45 points. Its binding points are, per row:
`ss` / `125 °C` / `1.08 V` for settling-limited rows (rate, `ENOB`, `SFDR`),
`ff` / `-40 °C` / `1.32 V` for power, and the mismatch Monte Carlo at every
point for `DNL` / `INL`.

## Architecture bound by this specification

- **CDAC.** Two 512-unit `cap_cmim` arrays (Metal5 bottom plate, TopMetal1
  top plate), `C_u = 13.98 fF` nominal from a 3.0 µm × 3.0 µm plate. The plate
  area is a floor: a designer may enlarge a unit but may not go below
  `9.0 µm²` without a new decision record. VCM-based merged-capacitor
  switching (bottom plates move between `VCM` and `VREFP` or `VREFN`, both
  sides every trial), so the comparator's common mode stays at `VCM`.
  Bottom-plate sampling through bootstrapped input switches.
- **Comparator.** A dynamic latched comparator of the StrongARM class,
  designed for this block (see the decision record for why the sibling
  comparator's netlist is not adopted as-is).
- **Controller.** Synchronous, clocked by the external 16 × `CLK`: 4 clocks
  sample, 10 bit trials, 2 clocks output and reset. RTL, synthesized with
  Yosys and placed and routed with OpenROAD through `klt`, in
  `sg13g2_stdcell`.
- **Digital PDN plan (closes T1 item 11 for the digital partition).**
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
  supply-spec run declaring `VDD` (`kind: supply`) and `VSS` (`kind:
  ground`) over Metal1, TopMetal1 and TopMetal2, reporting one island per
  supply and zero `missing_tie`. The straps keep the MIM clearance
  (`MIM.e`, 0.60 µm) from the CDAC: the digital partition's PDN stays inside
  the digital region. Wells and substrate in the analog partition are tied
  by drawn geometry declared in the same ERC spec's `ties[]`.

## Budgets behind the rows

All arithmetic is reproduced by `python3 spec/dr-0001-support/calc.py`.

**Noise (sets `ENOB`).** Ideal 10-bit `SNR` is 61.96 dB. At the target
(`SNDR ≥ 56.0 dB`) the non-quantization error power may be 2.95 × the
quantization power, i.e. `σ_total ≤ 0.495 LSB = 1.16 mV rms`; at the stretch
(`58.35 dB`) 1.30 ×, `σ_total ≤ 0.329 LSB`. The total is split in equal power
between sampling `kT/C` noise, comparator noise, and reference plus
distortion plus clock jitter: ≤ 0.286 LSB (`0.67 mV rms`) each at the
target, ≤ 0.190 LSB (`0.445 mV`) at the stretch. The array's differential
`kT/C` noise is `0.017 LSB` at `125 °C`; the array sits 293 × above the
`kT/C` floor, so matching, not noise, sizes `C_u`.

**Linearity (sets `C_u`).** The PDK model gives `σ(ΔC/C) = A_C / √A` with
`A_C = 1.0 %·µm` for `cap_cmim`; a simulator probe reproduces that constant
([`cmim_mismatch_probe.py`](dr-0001-support/cmim_mismatch_probe.py)). For
the 512-unit merged-capacitor array the per-transition `σ(DNL)` is
`√511 · σ_u = 22.6 σ_u` (Monte Carlo: the 99.73rd percentile of the per-draw
maximum is `68.1 σ_u` for `DNL` and `77.0 σ_u` for `INL`). The `DNL` row's
`0.75 LSB` is budgeted as `0.50 LSB` of mismatch and `0.25 LSB` of systematic
terms (incomplete settling, charge-injection residual, comparator loading);
the `INL` row as `0.70 LSB` and `0.30 LSB`. At `C_u = 13.98 fF`
(`σ_u = 0.333 %`) mismatch alone reaches `0.23 LSB` (`DNL`) and `0.26 LSB`
(`INL`); at a 2 × derated constant of `2.0 %·µm`, the margin this
specification keeps for the routing asymmetry the model cannot see, it
reaches `0.45 LSB` and `0.51 LSB` — inside both shares. The stretch `DNL`
row closes on the PDK constant only.

**Power.** At `C_u = 13.98 fF` and `VREF = 1.2 V` the CDAC draws 3.43 pJ per
conversion (`170.2 · C_u · VREF²`), `34 µW` at 10 MS/s: 2.9 % of the power
target. `FoM_W ≤ 250 fJ` at `ENOB 9.0` and 10 MS/s is `P ≤ 1.28 mW`, so the
two power rows are one constraint at the target point and the `FoM_W` row
additionally bounds the worst-corner power.

**Timing (sets the clock and the reference impedance).** A bit trial is
6.25 ns. Settling to 0.5 LSB in half of it needs `R_eff ≤ 115 Ω` for the
3.58 pF MSB block; the comparator has ≤ 1.7 ns (0.1 mV overdrive, measured
on this PDK over 45 points by the comparator sibling); the logic has the
remaining ≥ 1.47 ns. Acquisition in the 4-clock slot (25 ns) needs
`(R_source + R_on) · 7.16 pF` to settle in 21.8 ns at `400 Ω`; with a 12 ×
clock the slot is 6.25 ns and the input does not settle, which is why the
clock is 16 ×.

## Deferred rows — named, not specified

Offset error, gain error, comparator offset and kickback, absolute maximum
ratings, ESD and latch-up, on-die supply and reference decoupling, and a
serial interface are **not** rows of this specification. Each needs its own
decision record before it is claimed; none may be inferred from the rows
above. The bootstrapped input switch puts `VIN + VDD` (up to `2.64 V` at
`VDD = 1.32 V`) on its gate node, so some of its 1.2 V LV devices see
terminal voltages beyond the LV model's documented 1.5 V maximum
drain-source voltage, and the PDK publishes no reliability limit for that
stress: it is recorded here as an open integration risk, not resolved.

## Reproducing the numbers

```
python3 spec/dr-0001-support/calc.py                      # every derived figure above
python3 spec/dr-0001-support/cmim_mismatch_probe.py "$PDK_ROOT/ihp-sg13g2"   # PDK cap_cmim mismatch constant (one ngspice run)
```
