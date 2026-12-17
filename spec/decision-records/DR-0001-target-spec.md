# DR-0001: Target specification — ten-bit SAR ADC on IHP SG13G2

- **Status**: RATIFIED
- **Date**: 2026-12-15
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
  with mismatch disabled the spread is exactly zero).

What is **not** evidence here: no schematic, no netlist, no layout and no
transient simulation of this block exist. Every figure is a target or a
budget.

## Decision

**The target table in [`spec/target-spec.md`](../target-spec.md) (mirrored
row for row in `README.md`) is the ratified specification of this block.**
Its rows, test conditions, external models and corner matrix are binding as
written there. This record fixes the four choices that produced it.

### 1. The rows against the public record

| Source | Node | Supply | Resolution | Rate | SNDR | SFDR | INL / DNL | Power | `FoM_W` | Area |
|---|---|---|---|---|---|---|---|---|---|---|
| Liu et al., JSSC 2010 [1] | 0.13 µm | 1.2 V | 10 b | 50 MS/s | 57.0 dB | — | — | 0.826 mW | 29 fJ | 195 × 265 µm² |
| TI TLV1570 datasheet [2] | — | 2.7–5.5 V | 10 b | 1.25 MS/s | 57 dB (SINAD) | — | < ±1 LSB | 8 mW at 2.7 V | 11 pJ† | — |
| Microchip MCP3001 datasheet [3] | — | 2.7–5.5 V | 10 b | 200 kS/s | 61 dB (SINAD) | 80 dB | ±1 LSB max, ±0.5 / ±0.25 typ, no missing codes | 400 µA at 5 V | 11 pJ† | — |
| TI ADS7886 datasheet [4] | — | 2.35–5.25 V | 12 b | 1 MS/s | 72.25 dB (SINAD) | — | ±1.25 / ±1 LSB max | 3.9 mW at 3 V | 1.2 pJ† | — |
| Chen & Brodersen, JSSC 2006 [5] | 0.13 µm | — | 6 b | 600 MS/s | 34 dB | — | — | 5.3 mW | — | 0.12 mm² |
| **This block (target)** | SG13G2 | 1.2 V ± 10 % | 10 b | 10 MS/s | ≥ 56.0 dB | ≥ 66 dB | < 1.0 / < 0.75 LSB (3σ) | ≤ 1.2 mW | ≤ 250 fJ | ≤ 0.08 mm² |

† computed here from the datasheet's own headline figures with the
`2^ENOB` form of `FoM_W`; the datasheets do not state a figure of merit.

What the comparison shows, row by row:

- **Dynamic.** A 10-bit SAR ADC on the same node class and the same 1.2 V
  supply published `SNDR = 57.0 dB` at five times this block's rate [1].
  The target `≥ 56.0 dB` (`ENOB ≥ 9.0`) is 1 dB below it and the stretch
  (`≥ 58.35 dB`) 1.4 dB above it. `SFDR ≥ 66 dB` is the DRAFT table's own
  value, kept: 10 dB above the required `SNDR`, where the siblings'
  "minority term" convention asks for 6 dB.
- **Linearity.** Every 10-bit datasheet in the table specifies
  `INL`/`DNL` within ±1 LSB maximum [2, 3], and one of them guarantees no
  missing codes over temperature [3]. `|DNL| < 0.75 LSB` and `|INL| < 1.0
  LSB` at a 99.73 % yield sit inside that envelope and are the DRAFT
  table's own values, kept.
- **Power and area.** The 130 nm, 1.2 V design drew 0.826 mW at 50 MS/s in
  0.0517 mm² [1]. The target `≤ 1.2 mW` at 10 MS/s (`FoM_W = 234 fJ` at
  `ENOB 9.0`) and `≤ 0.08 mm²` are both looser than that result; the
  stretch (`≤ 0.6 mW`, `≤ 0.045 mm²`) is at or beyond it, which is what a
  stretch row is for.
- **Speed.** A 600 MS/s asynchronous SAR ADC was built in 0.13 µm CMOS [5],
  so a 160 MHz synchronous controller is not a speed limit of the node.

### 2. Topology selection

- **CDAC switching: VCM-based merged-capacitor switching (MCS), both sides
  every trial.** The closed-form switching energies in units of
  `C_u·VREF²` are 1363.3 (conventional), 255.5 (monotonic) and 170.2 (MCS)
  [1], [6], [7]; at the ratified `C_u` and `VREF` that is 274, 51 and 34 µW
  at 10 MS/s. Energy alone would not decide it — conventional still fits the
  power row — but MCS also halves the array (512 units per side instead of
  1024) and, in differential mode, leaves the comparator's input common
  mode at `VCM` for the whole conversion, where monotonic switching lets it
  fall from `VCM` toward the negative rail as the conversion proceeds [1].
  That matters here specifically because the comparator sibling has shown a
  StrongARM latch deciding in 0.6–0.85 ns at `VCM = 0.6 V` on this PDK at
  all 45 PVT points and has no evidence at a falling common mode. The price
  is a third reference pin (`VCM`), stated in the Reference row.
- **Unit capacitor: MIM `cap_cmim`, 3.0 µm square, `C_u = 13.98 fF`,
  512 units per side.** Sized by mismatch, not noise: the array is 293 ×
  above its `kT/C` floor. With the PDK's constant
  (`A_C = 1.0 %·µm`, `σ_u = 0.333 %`) the Monte Carlo of the 512-unit MCS
  array gives a 99.73rd-percentile `max|DNL|` of 0.23 LSB and `max|INL|` of
  0.26 LSB; at a 2 × derated constant, the margin kept for the routing
  asymmetry the model cannot see, 0.45 and 0.51 LSB. Both sit inside the
  mismatch shares of the rows (0.50 and 0.70 LSB). A 2.0 µm plate would
  give 0.68 LSB at the derated constant — no room for the systematic terms
  — and a 3.5 µm plate would buy little and cost array area and settling.
- **Sampling: bottom-plate, through bootstrapped input switches.**
  Bottom-plate because the gf180 sibling measured a −4.5 LSB `INL` bow
  when the comparator and the sampling switch sat on the sampled node (its
  DR-0014, which moved sampling to the bottom plates and kept the rest of
  its DR-0011 unchanged; DR-0045 later superseded its track-switch topology
  with the same choice). Bootstrapped because a CMOS transfer gate's
  on-resistance depends strongly on the voltage it passes [8]; the
  bootstrapped switch is the standard remedy, and its stress on 1.2 V
  devices is recorded as an open risk in the spec.
- **Controller: synchronous, external 16 × clock, 4 sample + 10 bit trial +
  2 output/reset clocks.** Asynchronous self-timing avoids a clock above
  the sample rate and gives each bit only the time its own decision needs
  [5]; here that buys nothing — at 6.25 ns per trial the logic has ≥ 1.47 ns
  after settling and a worst-case 1.7 ns comparator decision — and it would
  put the comparator → logic → CDAC loop inside every analog Monte Carlo
  run.
  The gf180 sibling reached the same conclusion for the same reasons (its
  DR-0008). 16 × rather than 12 × because acquisition needs it: with
  `C_in = 7.16 pF` per side and 400 Ω of source plus switch resistance the
  input settles to 0.5 LSB in 21.8 ns, which fits the 25 ns four-clock slot
  and not the 6.25 ns a 12 × clock leaves.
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
  PMOS). The PDK has no 1.8 V family; its 3.3 V devices are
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
  MIM. The 3.0 µm plate clears every one of them.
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
  run with `VDD`/`VSS` declared and every strap layer in the stackup, one
  island per supply and zero `missing_tie`. Because the MIM top plate is
  TopMetal1, the straps keep `MIM.e` clearance from the CDAC and the
  digital partition's grid stays inside the digital region. Wells and
  substrate in the analog partition have no tap cell to lean on: their ties
  are drawn geometry, declared in the ERC spec's `ties[]`.

### 4. Sibling adopt-or-keep

| Sibling | Kept (method and evidence) | Not adopted (reason) |
|---|---|---|
| `2AMLogic/sg13g2-comparator` (as of `0001cadf1`) | Bench methodology — offset Monte Carlo with committed seeds, transient-noise decision statistics, decision time versus overdrive ladder, kickback charge measurement — and its PDK findings: the LV models' mismatch terms are real and exercisable, and a single-tail StrongARM latch works at `VCM = 0.6 V` at all 45 PVT points (decision 0.596–0.850 ns at 50 mV overdrive). This is the evidence behind the constant-common-mode switching choice. | Its netlist as the ADC's comparator: input-referred noise 1.305 mV rms is 0.56 LSB, above the whole non-quantization budget of 0.495 LSB; a 20 µA static tail-bias branch (≈ 24 µW) is most of its power; and it is characterised at a 33.3 MHz strobe, not this block's 160 MHz. Its DR-0001 topology (single-tail StrongARM, no preamp) is the starting point. |
| `2AMLogic/sky130-sar-adc` (as of `334e6cd3`) | The evidence-record discipline (append-only records, FFT metadata, Monte Carlo seed and negative control, `klt yield` grading), and the lesson that linearity targets set before mismatch evidence existed had to be revised once the Monte Carlo ran (its DR-007). | Its numbers: `VREF = 1.8 V`, `C_u = 8.66 fF` from a 2.8 %·µm constant, `ENOB` targets that were later revised. None carries to a 1.2 V rail with a 1.0 %·µm constant. |
| `2AMLogic/gf180-sar-adc` (as of `de37b5b6`) | MCS switching (its DR-0011) with the closed-form energy comparison; bottom-plate sampling (its DR-0014, later DR-0045) and the measured reason for it; synchronous 16 × clocking with the 4 + 10 + 2 allocation (its DR-0008); the five evidence extension groups of its `sim/harness/evidence.py` (FFT metadata, linearity method, Monte Carlo scope and sigma, noise method, data provenance), which the harness bootstrap here copies; the reference, clock and input rows' habit of stating the external condition instead of assuming it. | Its numbers: a 3.3 V rail, `C_u = 35.65 fF` sized on a 2 %·µm placeholder on a PDK with no mismatch model, a 1 MS/s rate. |

## Alternatives considered

- **Ratify the DRAFT table unchanged.** Not chosen: it had no spec file, no
  unit capacitor, no reference, clock, `AREA-EFF` or corner rows, so no
  bench could have been written against it without inventing conditions.
  The eight original rows keep their values; the added rows state the
  conditions those values already implied.
- **Conventional or monotonic switching.** Not chosen (above). Conventional
  stays the fallback if the `VCM` pin proves costly to drive: it fits the
  power row (274 µW) at 8 × the switching energy and 2 × the array, and
  monotonic would force a comparator to be re-evidenced at a falling
  common mode.
- **A smaller unit capacitor (2.0–2.5 µm).** Rejected on the derated
  constant: 0.68 LSB (2.0 µm) and 0.55 LSB (2.5 µm) of mismatch alone leave
  no room for the systematic terms inside a 0.75 LSB row. The cost of the
  larger plate is paid in area: the 0.045 mm² stretch is outside the
  present estimate (≈ 0.05 mm²).
- **Asynchronous controller.** Not chosen (above); it becomes the right
  choice only if a later stretch beyond about 25 MS/s is pursued.
- **Adopt the comparator sibling's schematic outright.** Not chosen: it
  misses this block's noise budget by 2× and carries a static bias branch
  sized for a standalone part.
- **MOM capacitor.** Not chosen: no PDK model, no mismatch data.

## Spec lines affected

All rows of [`spec/target-spec.md`](../target-spec.md) — the table is
created by this record. In `README.md`, the target specification table is
replaced by the same rows and its `DRAFT` heading becomes `ratified`.

## Consequences

- Design issues may lock to the rows, the unit capacitor, the switching
  scheme and the clock allocation; nothing in the table may be changed
  without a new record.
- The table is deliberately looser than the published 130 nm result on
  dynamic range, power and area. Closing the rows on an open PDK with
  ngspice-only, Monte-Carlo-on-open-models evidence is the hard part, and
  the slack is where that risk is parked.
- The mismatch rows rest on the PDK's own constant, which the simulator
  reproduces but no foundry data in the repo confirms. The 2 × derated
  sizing is the hedge; if the true constant is worse than 2 %·µm the
  `DNL` row is the first to fail, and it fails in Monte Carlo before any
  layout exists.
- The stretch rows are not all reachable at once: `|DNL| < 0.5 LSB` closes
  on the PDK constant only, and `≤ 0.045 mm²` conflicts with the plate size
  the `DNL` target wants. 25 MS/s halves every time budget: the MSB block
  then wants `R_eff ≤ 46 Ω`, acquisition wants a source impedance near
  50 Ω, and the sibling's worst-corner comparator decision (1.66 ns) does
  not fit a 2.5 ns trial.
- The `VCM`-based scheme makes three reference pins, each with its own
  source-impedance bound, an integration requirement of the block.
- The bootstrapped input switch's device stress is unresolved and the PDK
  publishes no limit; a later record must either accept it with evidence or
  narrow the input range, which changes `LSB`.
- The MIM-on-TopMetal1 stack constrains the floorplan: the digital PDN
  straps and the CDAC cannot share TopMetal1 without `MIM.e` clearance.

## Open items

- Offset and gain error, comparator offset and kickback, absolute maximum
  ratings, ESD and latch-up, on-die decoupling, a serial interface: each is
  a later decision record (named in the spec's "Deferred rows").
- The bootstrap stress question, above.
- The final comparator design against the 0.67 mV rms and 1.7 ns budgets.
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
