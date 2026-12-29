# flow

Synthesis and place-and-route recipes (Yosys, OpenROAD), driven through klt.

## SAR controller synthesis (issue #40)

**Exploratory and pre-layout.** The 6.25 ns clock (16 x 10 MS/s) and
`SAMPLE_CYCLES = 4` come from a spec proposal that is not ratified. Nothing
here claims a spec row or a T1 item, and nothing has been placed or routed.

| File | What it is |
|---|---|
| `synthesize-request.json`, `synthesize-report.json` | `klt synthesize` of `sar_ctrl` onto `sg13g2_stdcell`, typical corner |
| `sar_ctrl_synth.v` | the one netlist everything below reads |
| `sta-request.json`, `sta-report.json` | `klt sta` of that netlist at three corners |
| `equiv-request.json`, `equiv-report.json` | `klt equiv` of that netlist against `rtl/sar_ctrl.v` |

Recorded with klt `0.10.16.dev169+gb56da446577e`, Yosys `0.67+post`, OpenROAD
`26Q3-1510-g6cb3f2b704`, IHP-Open-PDK 0.3.0. From the repository root, with
`PDK_ROOT` naming the directory that holds `ihp-sg13g2/`:

```sh
rm -rf flow/build
klt synthesize flow/synthesize-request.json --format json > flow/synthesize-report.json
cp flow/build/synth/sar_ctrl_synth.v flow/sar_ctrl_synth.v
klt sta flow/sta-request.json --work-dir flow/build/sta --format json > flow/sta-report.json
klt equiv flow/equiv-request.json --format json > flow/equiv-report.json
python3 verification/run.py --require-tools --netlist flow/sar_ctrl_synth.v
python3 verification/negative_controls.py --netlist flow/sar_ctrl_synth.v
```

The reports hold absolute paths from the host that wrote them.

### Area

| Instances | Flip-flops | Cell area | of which sequential |
|---|---|---|---|
| 157 | 30 | 2614.4 um2 | 1469.7 um2 |

Standard-cell area before placement: no utilisation, clock tree or routing.
A fresh run reproduces `netlist_sha256`
`e26b7954fc4d4e6d66e3357f876e4f6c77bfc27180c4e5f625f0a7a0d782fa22`.

### Timing

6.25 ns clock, ideal, no wire load. Every input has a 0.0 ns minimum and
1.0 ns maximum input delay, and every output a 0.0 ns minimum and 1.0 ns
maximum output delay, with 0.2 ns input slew and 0.02 pF output load. These
are assumptions about the neighbouring blocks, which do not exist yet.

| Corner | Setup slack (ns) | Hold slack (ns) | Violations |
|---|---|---|---|
| `slow_1p08V_125C` | 4.202 | 0.240 | 0 |
| `typ_1p20V_25C` | 4.633 | 0.157 | 0 |
| `fast_1p32V_m40C` | 4.822 | 0.109 | 0 |

Worst setup path (slow corner): `bit_idx[2]` to `data[2]`, register to
register, 1.839 ns to the capture pin through `dfrbpq_1` (0.329 ns), `nor4_1`,
`nand2_1`, `buf_1`, `a21oi_1`, `a21oi_1`. The worst hold-side check at every
corner is from the `rst_n` port to `sample_cnt[0]`.

### Equivalence, and the RTL change it needed

The verdict is `equivalent` (31 of 31 cells proven, all 30 flip-flops paired
by name) at `SAMPLE_CYCLES = 4`.

The first attempt, on the RTL as it stood, was `inconclusive`. `sample_cnt`
and `bit_idx` reset to non-zero values, and `sg13g2_stdcell` flip-flops only
reset to 0, so synthesis stored those bits inverted under anonymous net names
that the checker could not pair
([klayout-tools#12065](https://github.com/2AMLogic/klayout-tools/issues/12065)).
Both registers are loaded before every use, so `rtl/sar_ctrl.v` now resets
them to 0.

### Gate simulation

The seven tests of the RTL regression pass on the netlist with the PDK cell
models (zero delay, no SDF, `SAMPLE_CYCLES = 4` only). Two planted netlist
faults each fail a named test. CI has no PDK and does not run this; it checks
that the reports still hash-match the netlist and the RTL
(`verification/test_negative_controls.py`).

## Structural power delivery (T1 item 11)

**Every `klt place-and-route` request in this directory carries a `power`
block, and every digital claim built on one is gated on three reads, not
one.** Without `request.power`, `klt place-and-route` still reaches
`target_stage: "route"` and reports `status: "ok"` having run no `tapcell`,
no `global_connect`, no `pdngen` and no filler placement — the routed DEF
has no `SPECIALNETS` section at all, and gate-level LVS still reports
`match`, because a signal-only compare has nothing to say about power. That
is the exact shape `sky130-fpga#41` and `sky130-usb2-phy#59` shipped with.

**`power.row_rail.emitted: true` in a response is not evidence of a PDN
either.** It is a `sky130_fd_sc_hd`-only routing-obstruction fallback
(klayout-tools issue #1442): a real, drawn row-rail shape that keeps the
router from treating a standard cell's own `VPWR`/`VGND` rail as open space
even when `request.power` was omitted entirely. It draws no strap grid, runs
no `tapcell`, and inserts no filler — `emitted: true` only means the
fallback fired, never that a PDN exists.

The three gates, and where each is read:

1. **`power.pdn: true`** in the P&R response, with a named tapcell master.
2. **`power_connectivity.status: "match"`** in a `klt lvs` response — which
   requires `reference.form: "gate-level-verilog"`, the only reference form
   for which `klt lvs` runs the power/ground half of the compare at all.
   Gate on **both** `status` and `power_connectivity.status`; the exit code
   reflects the signal verdict only.
3. **A `klt erc` supply read** declaring `power_net`/`ground_net` as
   `"kind": "supply"` over every strap layer, reporting one electrical
   island per supply and zero `missing_tie`.

No `request-par.json` is scaffolded here, so gate 1 above stays out of
reach until one is: the scaffold generator (`everyblock/scaffold.sh`) has
no PDN strap geometry for this PDK — no verified tap and endcap masters or
strap layers to put in a `power` block. That is a gap in the generator's
coverage, not a statement about this PDK's standard-cell library, which the
generator has not characterized. To enable gate 1, establish which tap and
endcap masters and strap layers this PDK's flow uses, and write the
`power` block from what you establish — or add that geometry to the
generator's `pnr_power_*` tables and regenerate.
