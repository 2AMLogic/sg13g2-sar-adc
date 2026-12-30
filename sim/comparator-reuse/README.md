# comparator-reuse

Exploratory bench for issue #43: the comparator from
`2AMLogic/sg13g2-comparator` at this ADC's supply, common mode, array load and
corners. **No specification row is claimed, ratified or changed.** The
conditions are the draft ones of pull request #5 (`bench.py: SPEC_COMMIT`).
The reuse decision is in
[DR-0002](../../spec/decision-records/DR-0002-comparator-reuse.md).

The sibling files are vendored verbatim and pinned in
[`reuse.lock.json`](../../reuse.lock.json). `bench.py generate` and
`sim/tests/test_comparator_reuse.py` fail on a mismatched hash.

## Benches

| Netlist / request | What | Points |
|---|---|---|
| `tb_control` | The sibling's own regeneration deck at `ss_125c_1.32v`. Tolerance on `td_od01_ns` = 1.24379 ns: ±0.5 %, fixed in `bench.py` and committed before the run. | 1, local |
| `tb_decision_schematic`, `tb_decision_extracted` | ±0.1 mV and +50 mV, strobe 50 % to differential output at `VDD/2`; kickback on the array capacitors. | 45 each |
| `tb_ladder_extracted` | 36 levels, 0.04 mV apart, each decided after both opposite answers: trip point, then decision time at trip ±0.1 mV. | 45 |
| `tb_noise_on_schematic` | 9 levels (±3 mV), 100 strobes each, probit fit. | 45 |
| `tb_noise_off_schematic` | Negative control: noise off, 20 strobes. | 1, local |

Common conditions: `VCM = VDD/2`; each input is a floating node on 7.158 pF
(512 × 13.98 fF) whose other plate is an ideal source; 1 GΩ to `VCM` sets the
DC level; 20 fF on each output; 160 MHz strobe with 100 ps edges and 50 % duty;
20 µA into the bias diode (the sibling's `dut_ib`); MOS corners from
`cornerMOSlv.lib`. No capacitor or resistor corner applies: neither netlist
instantiates a PDK capacitor or resistor, and the array is an ideal capacitor.

## Limits of the method

- The array is one ideal capacitor per side. CDAC switch resistance, routing
  and reference impedance are not modelled.
- Noise is **not** device noise: ngspice has none in transient. One `trnoise`
  source per comparator injects the sibling's input-referred white density
  (36.27 nV/√Hz, from its loop-broken sub-model). The latch sets the noise
  bandwidth. `trnoise` cannot be seeded, so a rerun redraws.
- Noise uses 100 strobes per level (900 decisions per point). PR #5 asks for
  at least 1000 per level. It is run on the schematic netlist only.
- The trip point is known to ±0.02 mV (half a ladder step), so the extracted
  netlist's overdrive is 0.1 ± 0.02 mV.

## Running it

```sh
python3 bench.py generate
klt sim request-control.json --backend local -o OUT/control --report-out OUT/control.json.gz
for n in decision-schematic decision-extracted ladder-extracted; do
  klt sim request-$n.json --max-units-per-job 8 --wait-for-capacity 600 \
      -o OUT/$n --report-out OUT/${n//-/_}.json.gz
done
klt sim request-noise-on-schematic.json --max-units-per-job 4 --wait-for-capacity 600 \
    -o OUT/noise --report-out OUT/noise_on_schematic.json.gz
klt sim request-noise-off-schematic.json --backend local \
    -o OUT/noff --report-out OUT/noise_off_schematic.json.gz
python3 bench.py analyze OUT
```

If the fleet leaves points unrun, `python3 bench.py remainder RECORD_DIR...`
writes `request-*-rest.json` for just those points, and
`python3 bench.py analyze NEW_DIR --prior RECORD_DIR` merges old and new.

A decision that does not resolve makes its `.meas` fail, so `klt sim` reports
that corner as `error`. `analyze` lists it as non-resolving.

Committed reports, `results.json` and `summary.md` are under `records/`.
[`records/20261230-partial/record.md`](records/20261230-partial/record.md) is
the first, incomplete run;
[`records/20261230-complete/record.md`](records/20261230-complete/record.md)
adds the remaining points, so every grid has all 45.
