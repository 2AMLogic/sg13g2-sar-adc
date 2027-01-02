# DR-0001: Target specification — ten-bit SAR ADC on IHP SG13G2

- **Status**: RATIFIED in part — the rows marked `ratified` in the target
  table. Rows marked `design target` are proposed, not ratified.
- **Date**: 2026-12-15, revised before merge on 2026-12-24, 2026-12-29, 2026-12-31 and 2027-01-01
  after EE and market review. The revisions distinguish design targets from
  architecture decisions, ground `VREFN`, define sampling-edge time error,
  align the statistical decks, and size the CDAC against the acquisition window.
  The 2027-01-01 revision marks the settling bound a design target, unchanged
  in value, and defines the sampling sequence and comparator polarity.
- **Decided by**: Builder agent, issue #1; ratified through the route in
  `CLAUDE.md` — an EE review and a market review by two reviewers who are
  distinct from each other and from the author, recorded against this head,
  then operator ratification (`2am/ratification`). The merge of this record
  is the ratification act.
- **Supersedes**: none — first record for this decision
- **Superseded by**: (none while this record stands)
- **Related**: #1; [`spec/target-spec.md`](../target-spec.md);
  [`spec/dr-0001-support/calc.py`](../dr-0001-support/calc.py) and
  [`cmim_mismatch_probe.py`](../dr-0001-support/cmim_mismatch_probe.py),
  which reproduce every figure below; `flow/README.md` (the PDN gates this
  record's digital plan has to satisfy)

## Context

The block opened with a DRAFT target table in `README.md` and no spec file,
no decision record and no evidence behind any number. Every later issue —
CDAC, comparator, sampling network, controller, layout, characterization —
locks to that table, so its values have to be shown achievable before
anything is drawn. The lesson of the sibling canaries is specific: the
sky130 SAR ADC set its draft linearity targets at ±1 LSB and sized its unit
capacitor before any mismatch evidence existed, and once its
capacitor-mismatch Monte Carlo ran it had to propose relaxing them to ±2 LSB
(`2AMLogic/sky130-sar-adc`, DR-007).

Three sources of evidence are available to this record, and each is used
for what it can carry:

- **Public record** — published designs and vendor datasheets bound the
  dynamic, linearity and power rows from the far side (what has been built
  and sold), below.
- **The PDK's own models and rules** — IHP-Open-PDK v0.3.0 (`ihp-sg13g2`),
  read directly: the MIM capacitor model and its mismatch term, the MOS
  model header, the capacitor corner library, the MIM rule group, the
  standard-cell library and its LibreLane configuration. These bound the
  device choices, the unit capacitor and the corner matrix.
- **Reproducible arithmetic** — `spec/dr-0001-support/calc.py` derives every
  budget from the two sources above (noise, mismatch Monte Carlo with a
  committed seed, switching energy, timing, jitter, area estimate), and
  `cmim_mismatch_probe.py` checks the simulator against the reading of the
  PDK's mismatch constant (run 2026-12-15, ngspice 47.1: a 3 µm × 3 µm
  plate measures 13.979 fF with `σ(ΔC/C) = 0.339 %` against a predicted
  `0.333 %`; a 7 µm × 7 µm plate 74.619 fF and `0.138 %` against `0.143 %`;
  with mismatch disabled the spread is exactly zero). For each size, the
  probe requires the enabled sample sigma to agree with the predicted sigma
  within five approximate standard errors, `5 / √(2(N−1)) ≈ 11.2 %` relative
  at `N = 1000` independent Gaussian mismatch draws per size, as well as the
  zero-spread disabled control.

What is **not** evidence here: no schematic, no netlist, no layout and no
transient simulation of this block exist. Every figure is a target or a
budget.

## Decision

**The target table in [`spec/target-spec.md`](../target-spec.md) (mirrored
row for row in `README.md`) is the specification of this block, ratified in
part.** This record fixes the four choices that produced it.

- **Ratified** (scope and derived rows, with the test conditions, external
  models and corner matrix): supply, resolution and input topology, reference
  levels, synchronous clock schedule, CDAC and unit capacitor, comparator
  topology, digital controller and PDN, PVT corner set. Stretch entries are
  not ratified. Each target in this group follows from a scope choice, the
  PDK, or reproducible arithmetic.
- **Design targets** (not ratified): sampling rate, `ENOB`, `SFDR`,
  `DNL`/`INL`, active power, `FoM_W`, area, `AREA-EFF`, comparator noise and
  decision time, external clock sampling-edge time error, reference drive,
  input range and sampling switches, acquisition settling, digital timing.
  No `sim/` record backs
  them: published parts show what others built, not what this design does,
  and `calc.py` covers capacitor mismatch only. Design works toward these
  values and may not loosen them; a later record ratifies each once a `sim/`
  record supports it. This follows the sky130 sibling, which ratified its
  derived rows only (its DR-003). The comparator bounds are here because the
  same-PDK measurements do not show the pair is reachable (§4). The reference
  drive limits await a switched-charge and droop derivation for each rail (the
  gf180 sibling's DR-0002 method); the input range and bootstrapped switches
  await device-stress and settling evidence; acquisition settling awaits
  schematic and extracted full-scale step records in both directions (the
  estimate in §2 leaves 0.138 ns and measures no switch); digital timing awaits
  three-corner STA.

The digital schedule fixes the 16 × clock. The 20 ps rms sampling-edge
time-error allocation comes from the same noise budget as comparator noise.
Both depend on the proposed `ENOB` and `SFDR`. Retain 20 ps in the integration
budget (5 ps at stretch) until a `sim/` record quantifies the headroom at
the limiting dynamic corner. A record changing sampling rate, `ENOB`,
`SFDR` or comparator noise must re-derive both noise allocations.

The clock allocation is graded on the sampling instants themselves. A
bit-clock spectrum can pass while they fail: a 25 ps peak modulation at 5 MHz
is 17.7 ps rms over all edges at 160 MHz but 25 ps rms on every 16th edge.
`SFDR` is graded on the worst seeded run at each point, not on a mean, so a
spur seen in any recorded run counts against the bound.

### 1. The rows against the public record

| Source | Node | Supply | Resolution | Rate | SNDR | SFDR | INL / DNL | Power | `FoM_W` | Area |
|---|---|---|---|---|---|---|---|---|---|---|
| Liu et al., JSSC 2010 [1] | 0.13 µm | 1.2 V | 10 b | 50 MS/s | 57.0 dB | — | — | 0.826 mW | 29 fJ | 195 × 265 µm² |
| TI TLV1570 datasheet [2] | — | 2.7–5.5 V | 10 b | 625 kS/s at 3 V (1.25 MS/s at 5 V) | 57 dB (SINAD) | — | < ±1 LSB | 8 mW at 2.7 V | 22 pJ† | — |
| Microchip MCP3001 datasheet [3] | — | 2.7–5.5 V | 10 b | 200 kS/s | 61 dB (SINAD) | 80 dB | ±1 LSB max, ±0.5 / ±0.25 typ, no missing codes | 400 µA at 5 V | 11 pJ† | — |
| TI ADS7886 datasheet [4] | — | 2.35–5.25 V | 12 b | 1 MS/s | 72.25 dB (SINAD) | — | ±1.25 / ±1 LSB max | 3.9 mW at 3 V | 1.2 pJ† | — |
| Chen & Brodersen, JSSC 2006 [5] | 0.13 µm | — | 6 b | 600 MS/s | 34 dB | — | — | 5.3 mW | — | 0.12 mm² |
| TI ADS7884 datasheet [16] | — | 2.7–5.5 V | 10 b | 3 MS/s | 61.7 dB typ, 60 dB min (at 100 kHz) | 81 dB typ (at 100 kHz) | ±0.8 / ±0.8 LSB max | 6.8 mW at 3 V, 2.5 MS/s | — | — |
| TI ADC10040 datasheet [17] | — | 3 V | 10 b | 40 MS/s | 59.5 dB typ, 57.8 dB min over temperature | 80 dBc typ, excluding HD2 and HD3 | ±1.0 / ±0.9 LSB max | 55.5 mW, with reference | 1.8 pJ† | — |
| TI ADC3910S025 datasheet [18] | — | 1.8 V | 10 b | 25 MS/s | 59.9 dBFS typ (SINAD) | 66 dBFS typ, with harmonics | ±1 LSB INL, no missing codes | 41 mW | — | — |
| Firlej et al., TWEPP 2024 abstract [19] | 0.13 µm | — | 10 b | 40 MS/s (up to 50) | ENOB > 9.5 b | — | < 0.5 LSB | 0.68 mW | 23 fJ† | — |
| **This block (target)** | SG13G2 | 1.2 V ± 10 % | 10 b | 10 MS/s | ≥ 56.0 dB | ≥ 66 dBc | < 1.0 / < 0.75 LSB (3σ) | ≤ 1.2 mW | ≤ 250 fJ | ≤ 0.08 mm² |

† computed here from the datasheet's own headline figures with the
`2^ENOB` form of `FoM_W`; those sources do not state a figure of merit.
Packaged parts include buffers, reference or I/O drivers in their power, so
their figures of merit are not like for like.

What the comparison shows, row by row:

- **Dynamic.** A 10-bit SAR ADC on the same node class and the same 1.2 V
  supply published `SNDR = 57.0 dB` at five times this block's rate [1].
  The target `≥ 56.0 dB` (`ENOB ≥ 9.0`) is 1 dB below it and 1.8 dB below the
  ADC10040's over-temperature minimum [17]; it is graded with an ideal clock.
  The stretch (`≥ 58.35 dB`) is 1.4 dB above [1]. `SFDR ≥ 66 dBc` is the DRAFT
  table's own value, kept: 10 dB above the required `SNDR`, where the
  siblings' "minority term" convention asks for 6 dB. It counts every spur,
  harmonics included, relative to the carrier (dBc); the ADC10040's 80 dBc
  excludes HD2 and HD3 (HD3 −77 dB typ, −66.7 dB limit) [17] and the
  ADS7884's figure is at 100 kHz [16], so neither compares directly.
- **Linearity.** The 10-bit datasheets specify `INL`/`DNL` maxima between
  ±0.8 and ±1 LSB [2, 3, 16, 17], and one guarantees no missing codes over
  temperature [3]. `|DNL| < 0.75 LSB` is inside every `DNL` limit listed;
  `|INL| < 1.0 LSB` trails the ADS7884's 0.8 LSB maximum. Ours are 99.73 %
  mismatch-yield bounds and theirs are datasheet limits. Both are the DRAFT
  table's own values, kept. A sweep or draw with a transition outside the input
  range fails `INL` as well as `DNL`: no conversion can observe that level, so
  it has no measured linearity, and dropping it would flatter the yield.
- **Power and area.** Power is not a strength of the target. `≤ 1.2 mW` at
  10 MS/s is `FoM_W = 234 fJ` at `ENOB 9.0`, against 29 fJ [1] and about
  23 fJ [19] on the same node class; the stretch `≤ 0.6 mW` is 117 fJ, still
  4 × worse than [1]. On area, `≤ 0.08 mm²` is looser than the 0.052 mm² of
  [1] and only the `≤ 0.045 mm²` stretch beats it; ours is a bounding box and
  theirs is active core.
- **Speed.** A 600 MS/s asynchronous SAR ADC was built in 0.13 µm CMOS [5],
  so a 160 MHz synchronous controller is not a speed limit of the node. The
  stretch rate is stated at `tt`, 27 °C, 1.2 V, which narrows the DRAFT
  table's unqualified `≥ 25 MS/s`.
- **Integration cost.** The user drives three low-impedance reference pins and
  a 16 × clock; the ADC3910 and ADC10040 have an internal reference and take a
  sample-rate clock [17, 18].

### 2. Topology selection

- **CDAC switching: VCM-based merged-capacitor switching (MCS).** The
  initial comparison is at midscale. Each of the next nine trials steers
  one matched group on each side, in opposite directions, according to the
  preceding comparator decision. The 256-through-1 binary groups contain
  511 units and the dummy supplies the 512th, as assumed by the mismatch
  model. The target spec defines the decode of the controller's trial word.
  The closed-form switching energies in units of
  `C_u·VREF²` are 1363.3 (conventional), 255.5 (monotonic) and 170.2 (MCS)
  [1], [6], [7]; at the ratified `C_u` and `VREF` that is 274, 51 and 34 µW
  of ideal reference switching power at 10 MS/s. MCS also halves the array
  (512 units per side instead of
  1024) and, in differential mode, leaves the comparator's input common
  mode at `VCM` for the whole conversion, where monotonic switching lets it
  fall from `VCM` toward the negative rail as the conversion proceeds [1].
  That matters here specifically because the comparator sibling has shown a
  StrongARM latch deciding in 0.6–0.85 ns at `VCM = 0.6 V` on this PDK at
  all 45 PVT points and has no evidence at a falling common mode. The price
  is a third reference pin (`VCM`), stated in the Reference row.
- **Unit capacitor: MIM `cap_cmim`, 3.0 µm square, `C_u = 13.98 fF`,
  512 units per side.** Set by mismatch, not noise: the array is 172 ×
  above its `kT/C` floor. With the PDK's constant
  (`A_C = 1.0 %·µm`, `σ_u = 0.333 %`) the Monte Carlo of the 512-unit MCS
  array, both sides drawn independently, gives a 99.73rd-percentile
  `max|DNL|` of 0.16 LSB and `max|INL|` of 0.18 LSB; at a 2 × derated
  constant, the margin kept for the routing asymmetry the model cannot see,
  0.32 and 0.36 LSB. A 2.0 µm plate would still fit the mismatch shares (0.49
  of 0.50 and 0.55 of 0.70 LSB derated), so mismatch alone does not require
  3.0 µm. The 3.0 µm floor is kept as margin: at 2.0 µm the `DNL` share has
  0.01 LSB to spare on a derating that nothing has confirmed, and the floor
  may be lowered only by a record with extracted-layout evidence. A larger
  plate improves matching but increases input load, settling time and area.
  The acquisition budget below applies to the selected unit and must be
  repeated for any resize. An earlier draft
  omitted the two-side average and overstated the mismatch figures by `√2`.
- **Sampling: bottom-plate (ratified), through bootstrapped input switches
  (design target).**
  Bottom-plate because the gf180 sibling measured a −4.5 LSB `INL` bow
  when the comparator and the sampling switch sat on the sampled node (its
  DR-0014, which moved sampling to the bottom plates and kept the rest of
  its DR-0011 unchanged; DR-0045 later superseded its track-switch topology
  with the same choice). Bootstrapped because a CMOS transfer gate's
  on-resistance depends strongly on the voltage it passes [8]; the
  bootstrapped switch is the standard remedy, and its stress on 1.2 V
  devices is recorded as an open risk in the spec. The spec fixes the order:
  the top-plate clamp opens first (the aperture), then the bottom plates leave
  the input, then they go to `VCM`. Charge on each top node is then
  `C (VCM − VIN) + C_p VCM`, so with `k = C / (C + C_p)`
  `V_top = VCM − k (VIN − VCM)` on each side and
  `V_top,p − V_top,n = −k (VINP − VINN)` (the charge derivation of the gf180
  sibling's DR-0014). Hence `cmp = 1` must mean `V_top,n > V_top,p` for
  [`rtl/sar_ctrl.v`](../../rtl/sar_ctrl.v), which keeps a bit on `cmp = 1`.
  `sim/tests/test_spec_decode.py` checks this arithmetic, not a circuit.
- **Controller: synchronous, external 16 × clock, 4 sample + 10 bit trial +
  2 output/reset clocks.** Asynchronous self-timing avoids a clock above
  the sample rate and gives each bit only the time its own decision needs
  [5]; here that buys nothing — at 6.25 ns per trial the logic has ≥ 1.42 ns
  after settling and the proposed 1.7 ns comparator decision — and it would
  put the comparator → logic → CDAC loop inside every analog Monte Carlo
  run.
  The gf180 sibling reached the same conclusion for the same reasons (its
  DR-0008). The controller implements the schedule with `SAMPLE_CYCLES = 4`.
  At 10 MS/s those four clocks give 25 ns for a full-scale step to settle
  to 0.5 LSB. At 100 Ω per source, allocate 300 Ω per side to the switch
  and wiring across input and PVT and 0.30 pF to their combined capacitance.
  The nominal array alone takes 21.8 ns. At the settling-limited point
  (`mos_ss`, 125 °C, 1.08 V) the `cap_wcs` area term increases by 10 %.
  Including perimeter and temperature gives 7.852 pF per side before
  parasitics. The loaded estimate is 24.862 ns against 25 ns, with just
  0.138 ns to spare. The spec requires both capacitor extremes here in
  addition to the 45-point grid for the selected plate and every resize.
  Switch sizing, extracted loading and actual track time remain to be
  demonstrated by transient simulation. At 400 MHz neither
  acquisition (10 ns) nor the logic slack (−0.45 ns) closes, so 25 MS/s stays
  proposed.
- **Comparator: a StrongARM-class dynamic latch designed in this block.**
  See "Sibling adopt-or-keep" below for why the sibling's netlist is a
  reference and not a part.

### 3. PDK device and metal choices

All facts in this section are read from the IHP-Open-PDK v0.3.0 install
(`ihp-sg13g2`); file names are given so each can be re-read.

- **MOS: `sg13_lv_nmos` / `sg13_lv_pmos` only.** PSP 103.6 models in
  `libs.tech/ngspice/models/sg13g2_moslv_mod.lib` / `cornerMOSlv.lib`:
  1.2 V core, documented maximum drain-source voltage 1.5 V, valid
  `L = 0.13–10 µm`, `W = 0.15–10 µm`, `TNOM = 27 °C`; corners `mos_tt`,
  `mos_ss`, `mos_ff`, `mos_sf`, `mos_fs`, each with a `_mismatch` section
  (`sg13g2_moslv_mismatch.lib`, `delvto_mm` 0.0039 for NMOS and 0.0022 for
  PMOS). The `sg13g2_moslv_parm.lib` LV cards set
  `VGS_MAX`, `VGD_MAX`, `VGB_MAX`, `VDS_MAX`, `VDB_MAX` and `VSB_MAX` to
  1.6 V under `SWSOA`. The model file `sg13g2_moslv_mod.lib` defaults
  `SWSOA` to zero, so check each terminal pair explicitly, including the
  tighter 1.5 V drain-source rating. The PDK has no 1.8 V family; its 3.3 V devices are
  I/O devices and are not used.
- **Capacitor: `cap_cmim`** (`capacitors_mod.lib`, corner library
  `cornerCAP.lib`): `CJ = 1.5 fF/µm²`, `CJSW = 40 aF/µm`, `TC1 = 3.6 × 10⁻⁶
  /°C`, series resistance 55 mΩ; process corners `cap_typ`, `cap_bcs`
  (0.9 ×), `cap_wcs` (1.1 ×), with a 3.3 % one-sigma global spread in
  `capacitors_stat.lib`; per-instance mismatch in
  `capacitors_mod_mismatch.lib`. The plates are **Metal5 (bottom) and
  TopMetal1 (top)** — the PDK's rule deck recognises a MIM as the dielectric
  over `Metal5` under `TopMetal1` with `Vmim` — and the model file's own
  "top (Metal3)" comment is stale on that point. The MIM rule group
  (`sg13g2_maximal.drc`): `MIM.a` minimum width 1.14 µm, `MIM.b` minimum
  space 0.60 µm, `MIM.e` TopMetal1-to-MIM space 0.60 µm, `MIM.f` minimum
  area 1.30 µm², `MIM.g` maximum area 5625 µm², `MIM.h` `TopVia1` over
  MIM. A 3.0 µm square plate meets the width and area rules (`MIM.a`,
  `MIM.f`, `MIM.g`). `MIM.b`, `MIM.e` and `MIM.h` depend on neighbouring
  geometry and have to be verified on the drawn layout.
- **Why not MOM.** The PDK ships no MOM device: no model, no mismatch data,
  no entry in the extraction decks, so a MOM's value and its matching would
  rest on parasitic extraction alone. A matching-limited array whose
  linearity rows have to be Monte-Carlo'ed on PDK models has to be MIM.
- **Digital: `sg13g2_stdcell`, revision 0.1.4** — 84 cells, site `CoreSite`
  0.48 × 3.78 µm, `VDD`/`VSS` rails on Metal1 (0.44 µm), Liberty views at
  three corners (`typ_1p20V_25C`, `slow_1p08V_125C`, `fast_1p32V_m40C`),
  fillers `sg13g2_fill_1`/`_2`, decaps `sg13g2_decap_4`/`_8`, antenna diode
  `sg13g2_antennanp`. **The library is tapless:** IHP's own
  `libs.tech/librelane/sg13g2_stdcell/config.tcl` says "There are no endcap
  and welltie cells in ihp-sg13g2" and the PDK-level `config.tcl` sets
  `FP_TAPCELL_DIST 0`.
- **Digital PDN plan (T1 item 11, per `flow/README.md`).** The grid is the
  library's own configuration, taken as `klt place-and-route`'s
  `power: {preset: sg13g2}` with `library.tapcell: null`: Metal1 follow-pin
  rails 0.44 µm; TopMetal1 vertical and TopMetal2 horizontal straps 2.2 µm
  wide on a 75.6 µm pitch with 4.0 µm spacing and 13.6 µm offset; signal
  routing `Metal2`–`TopMetal2`. A powered run must answer `power.pdn: true`
  **and** `power.tapless: true` with a null tap master — the documented way
  a tapless library passes item 11 where `flow/README.md`'s "named tapcell
  master" wording would otherwise never close — and `klt lvs` against a
  `gate-level-verilog` reference must return `status: match` together with
  `power_connectivity.status: match`, followed by a `klt erc` supply-spec
  run declaring `VDD` and `VSS` as `kind: supply`. Include Metal1 through
  Metal5, TopMetal1 and TopMetal2 in the ERC stackup and connect adjacent
  metals with Via1 through Via4, TopVia1 and TopVia2. Require
  `erc_status: clean`, one electrical island per supply and zero
  `erc.missing_tie` findings, with `erc.net_connectivity` for both supplies and
  `erc.missing_tie` for every expected tie listed in `erc_coverage.checked`.
  Because the MIM top plate is TopMetal1, the straps keep `MIM.e` clearance
  from the CDAC and the
  digital partition's grid stays inside the digital region. Wells and
  substrate in the analog partition have no tap cell to lean on: their ties
  are drawn geometry, declared in the ERC spec's `ties[]`. These are
  acceptance criteria; item 11 closes only on the routed grid and its LVS
  and ERC results.

### 4. Sibling adopt-or-keep

| Sibling | Kept (method and evidence) | Not adopted (reason) |
|---|---|---|
| `2AMLogic/sg13g2-comparator` (as of `0001cadf1`) | Bench methodology — offset Monte Carlo with committed seeds, transient-noise decision statistics, decision time versus overdrive ladder, kickback charge measurement — and its PDK findings: the LV models' mismatch terms are real and exercisable, and a single-tail StrongARM latch works at `VCM = 0.6 V` at all 45 PVT points (decision 0.596–0.850 ns at 50 mV overdrive). This is the evidence behind the constant-common-mode switching choice. | Its netlist as the ADC's comparator: input-referred noise 1.305 mV rms is 0.56 LSB at `VREF = 1.2 V`, above the whole non-quantization budget of 0.42 LSB, and its worst PVT point is 1.773 mV, 3.5 × this block's 0.50 mV design target; a 20 µA static tail-bias branch (≈ 24 µW) is most of its power; and it is characterised at a 33.3 MHz strobe, not this block's 160 MHz. Its DR-0001 topology (single-tail StrongARM, no preamp) is the starting point. |
| `2AMLogic/sky130-sar-adc` (as of `334e6cd3`) | The evidence-record discipline (append-only records, FFT metadata, Monte Carlo seed and negative control, `klt yield` grading), and the lesson that linearity targets set before mismatch evidence existed had to be revised once the Monte Carlo ran (its DR-007). | Its numbers: `VREF = 1.8 V`, `C_u = 8.66 fF` from a 2.8 %·µm constant, `ENOB` targets that were later revised. None carries to a 1.2 V rail with a 1.0 %·µm constant. |
| `2AMLogic/gf180-sar-adc` (as of `de37b5b6`) | MCS switching (its DR-0011) with the closed-form energy comparison; bottom-plate sampling (its DR-0014, later DR-0045) and the measured reason for it; synchronous 16 × clocking with the 4 + 10 + 2 allocation (its DR-0008); the five evidence extension groups of its `sim/harness/evidence.py` (FFT metadata, linearity method, Monte Carlo scope and sigma, noise method, data provenance), which the harness bootstrap here copies; the reference, clock and input rows' habit of stating the external condition instead of assuming it. | Its numbers: a 3.3 V rail, `C_u = 35.65 fF` sized on a 2 %·µm placeholder on a PDK with no mismatch model, a 1 MS/s rate. |

At 0.1 mV overdrive the comparator sibling at `0001cadf1` reports two
45-point maxima for the baseline latch. The nominal common-mode sweep
(`sim/comparator-decision-cm-band/campaigns/20261011-94b6bc5b4/comparison.md`,
`vcm-nom`) reaches 1.662 ns. The size sweep
(`sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/grading.md`,
row 3c) reaches 1.705 ns at `ss` / −40 °C / 1.08 V. The latter exceeds the
1.7 ns allocation by 5 ps. The controller budget uses the allocation and
requires a fresh measurement of the integrated comparator.

The sibling's later noise study, its DR-0034 (`spec/decision-records/0034-row2-noise-design-direction.md`
at `0001cadf1`, itself proposed and unratified), found that no measured
candidate reaches even 1.0 mV rms grid mean. Its lowest full-grid result is
1.041 mV mean (against 1.338 mV for its control on the same bench), with a
worst 0.1 mV decision of 1.977 ns, over this block's 1.7 ns. The 1.773 mV
worst point above comes from the sibling's noise campaign
(`sim/klt-corner-verification/campaigns/20261009-issue81/noise_full.md`). A
larger latch at higher power may meet both of this block's bounds, but
nothing on record tests that, so both are design targets and only the
StrongARM topology is ratified.

## Alternatives considered

- **Ratify the DRAFT table unchanged.** Not chosen: it had no spec file, no
  unit capacitor, no reference, clock, `AREA-EFF` or corner rows, so no
  bench could have been written against it without inventing conditions.
  The eight original rows keep their values; the added rows state the
  conditions those values already implied.
- **Conventional or monotonic switching.** Not chosen (above). Conventional
  stays the fallback if the `VCM` pin proves costly to drive. Its ideal
  reference load is 274 µW at 8 × the switching energy and 2 × the array, and
  monotonic would force a comparator to be re-evidenced at a falling
  common mode.
- **A smaller unit capacitor (2.0–2.5 µm).** Not chosen. It fits the
  mismatch shares (0.49 and 0.39 LSB of `DNL` derated) and would ease the
  0.045 mm² area stretch, outside the present estimate (≈ 0.05 mm²), but
  spends the margin against a mismatch constant no foundry data here
  confirms. See §2.
- **Full-scale stimulus, or `VREF = 1.2 V`, for the noise budget.** Not
  chosen: the `ENOB` row is graded at −1 dBFS and at every supply, so the
  budget is taken at −1 dBFS and 1.08 V. A draft that budgeted at full scale
  (0.67 mV comparator, 25 ps jitter) reaches only 55.8 dB there. Changing the
  stimulus to match would have relaxed the row.
- **Asynchronous controller.** Not chosen (above); it becomes the right
  choice only if a later stretch beyond about 25 MS/s is pursued.
- **Adopt the comparator sibling's schematic outright.** Not chosen: it
  misses this block's noise design target by 3.5 × at its worst PVT point
  (1.773 mV against 0.50 mV) and carries a static bias branch
  sized for a standalone part.
- **MOM capacitor.** Not chosen: no PDK model, no mismatch data.

## Spec lines affected

All rows of [`spec/target-spec.md`](../target-spec.md) — the table is
created by this record. In `README.md`, the target specification table is
replaced by the same rows and its `DRAFT` heading becomes `partially
ratified`.

## Consequences

- Design issues may lock to the ratified rows, the unit capacitor, the
  switching scheme and the clock allocation, and work toward the design
  targets; nothing in the table may be changed without a new record.
- The table is deliberately looser than the published 130 nm results on
  dynamic range, power and area. Closing the rows on an open PDK with
  ngspice-only, Monte-Carlo-on-open-models evidence is the hard part, and
  the slack is where that risk is parked.
- The mismatch rows rest on the PDK's own constant, which the simulator
  reproduces but no foundry data in the repo confirms. The 2 × derated
  sizing is the hedge; if the true constant is worse than about 3 %·µm the
  `DNL` mismatch share is the first to fail, and it fails in Monte Carlo before any
  layout exists.
- The stretch rows are not all reachable at once: `|DNL| < 0.5 LSB` closes
  on the PDK constant only (with the 0.25 LSB systematic share), and `≤ 0.045 mm²` conflicts with the plate size
  the `DNL` target wants. At 25 MS/s the track slot shrinks to 10 ns,
  requiring about 183 Ω or less for the entire path at the nominal array
  load. The MSB block then needs `R_eff ≤ 46 Ω`. Half of the 2.5 ns trial
  goes to settling, leaving 1.25 ns for the comparator and logic together.
- The `VCM`-based scheme makes three reference pins, each with its own
  source-impedance bound (proposed), an integration requirement of the block.
- At a boosted gate of 2.64 V and a grounded body, `VGB` exceeds the
  1.6 V model limit by 1.04 V. The switch design must demonstrate compliance
  with the terminal limits in §3 or revisit the input range in a later
  record. Narrowing that range changes `LSB`.
- The MIM-on-TopMetal1 stack constrains the floorplan: the digital PDN
  straps and the CDAC cannot share TopMetal1 without `MIM.e` clearance.

## Open items

- Offset and gain error, comparator offset and kickback, absolute maximum
  ratings, ESD and latch-up, on-die decoupling, a serial interface: each is
  a later decision record (named in the spec's "Deferred rows"). The `DNL`
  row's no-missing-codes condition includes both rail codes, so offset and
  gain error must already leave each rail transition inside `±VREF`; with no
  trim or calibration in this record, that is unproven and may prove the
  tighter constraint on the comparator.
- Before the first `flow/request-par.json`, the digital flow owner must
  update gate 1 in `flow/README.md` to cover the SG13G2 tapless case in §3.
  Require `power.pdn: true`, `power.tapless: true` and a null tap master
  together. Keep the named-master check for libraries that insert taps.
- The bootstrap stress question, above.
- The final comparator design against the 0.50 mV rms and 1.7 ns design
  targets. The noise target is 3.5 × below the sibling's worst measured point
  (1.773 mV; see §4 and the sibling's DR-0034).
- `sim/` records for the design-target rows, and the records that then
  ratify them.
- An `economy-review` verdict and a placed digital block, without which the
  `AREA-EFF` utilization floors are the convention's defaults rather than
  this block's own evidence.

## References

1. C.-C. Liu, S.-J. Chang, G.-Y. Huang, Y.-Z. Lin, "A 10-bit 50-MS/s SAR ADC
   with a monotonic capacitor switching procedure," *IEEE J. Solid-State
   Circuits*, 45(4):731–740, Apr. 2010. doi:10.1109/JSSC.2010.2042254
2. Texas Instruments, *TLV1570 2.7-V to 5.5-V 8-channel 10-bit 1.25-MSPS
   serial analog-to-digital converter*, datasheet SLAS169B, 1997 (rev.
   2000).
3. Microchip Technology, *MCP3001 2.7 V 10-bit A/D converter with SPI
   serial interface*, datasheet DS21293C, 2007.
4. Texas Instruments, *ADS7886 12-bit, 1-MSPS, micro-power, miniature SAR
   analog-to-digital converters*, datasheet SLAS492B, 2005 (rev. 2016).
5. S.-W. M. Chen, R. W. Brodersen, "A 6-bit 600-MS/s 5.3-mW asynchronous
   ADC in 0.13-µm CMOS," *IEEE J. Solid-State Circuits*, 41(12):2669–2680,
   Dec. 2006. doi:10.1109/JSSC.2006.884231
6. V. Hariprasath, J. Guerber, S.-H. Lee, U.-K. Moon, "Merged capacitor
   switching based SAR ADC with highest switching energy-efficiency,"
   *Electronics Letters*, 46(9):620–621, 2010. doi:10.1049/el.2010.0706
7. B. P. Ginsburg, A. P. Chandrakasan, "An energy-efficient charge recycling
   approach for a SAR converter with capacitive DAC," *Proc. IEEE ISCAS*,
   2005, pp. 184–187. doi:10.1109/ISCAS.2005.1464555
8. B. Razavi, "The bootstrapped switch [a circuit for all seasons]," *IEEE
   Solid-State Circuits Magazine*, 7(3):12–15, 2015.
   doi:10.1109/MSSC.2015.2449714
9. M. Saberi, R. Lotfi, K. Mafinezhad, W. A. Serdijn, "Analysis of power
   consumption and linearity in capacitive digital-to-analog converters used
   in successive approximation ADCs," *IEEE Trans. Circuits Syst. I*,
   58(8):1736–1748, 2011. doi:10.1109/TCSI.2011.2107214
10. B. Razavi, "The StrongARM latch [a circuit for all seasons]," *IEEE
    Solid-State Circuits Magazine*, 7(2):12–17, 2015.
    doi:10.1109/MSSC.2015.2418155
11. R. H. Walden, "Analog-to-digital converter survey and analysis," *IEEE
    J. Sel. Areas Commun.*, 17(4):539–550, 1999. doi:10.1109/49.761034
12. IEEE Std 1241-2010, *IEEE Standard for Terminology and Test Methods for
    Analog-to-Digital Converters*. doi:10.1109/IEEESTD.2011.5692956
13. J. L. McCreary, P. R. Gray, "All-MOS charge redistribution
    analog-to-digital conversion techniques—Part I," *IEEE J. Solid-State
    Circuits*, 10(6):371–379, 1975. doi:10.1109/JSSC.1975.1050629
14. J.-B. Shyu, G. C. Temes, F. Krummenacher, "Random error effects in
    matched MOS capacitors and current sources," *IEEE J. Solid-State
    Circuits*, 19(6):948–956, 1984. doi:10.1109/JSSC.1984.1052250
15. H.-S. Lee, D. A. Hodges, P. R. Gray, "A self-calibrating 15 bit CMOS A/D
    converter," *IEEE J. Solid-State Circuits*, 19(6):813–819, 1984.
    doi:10.1109/JSSC.1984.1052231
16. Texas Instruments, *ADS7884/ADS7885 10-/8-bit, 3-MSPS, micro-power,
    miniature SAR analog-to-digital converters*, datasheet SLAS567, 2008.
17. Texas Instruments, *ADC10040/ADC10040Q 10-bit, 40 MSPS, 3 V, 55.5 mW A/D
    converter*, datasheet SNAS224M, 2013.
18. Texas Instruments, *ADC3910Dx and ADC3910Sx 10-bit, 25 to 125 MSPS
    analog-to-digital converters*, datasheet SBASAD1A, 2024.
19. M. Firlej et al., "Development of a 10-bit ultra-low power SAR ADC with
    internal threshold in 130 nm CMOS technology," TWEPP 2024 contribution,
    https://indico.cern.ch/event/1381495/contributions/5988556 (the measured
    ADC it extends: JINST 18, P11013, 2023; figures here are from the
    abstract).
