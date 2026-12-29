# cdac-linearity

**Exploratory.** Static linearity of the capacitor DAC array from unit
mismatch, before anything is drawn. The topology (512 units per side, 3 um
square `cap_cmim`, VCM-based merged-capacitor switching, bottom-plate
sampling) is that of the draft spec in PR #5, which is not ratified. No
specification row is claimed, ratified or changed by anything here.

| File | What it is |
|---|---|
| `../../design/cdac/gen_cdac.py` | Generator of the differential array netlist (unit size, bit weights, unit count). |
| `cdac.py` | Testbench composition, transition-level reconstruction, hand calculation. |
| `run.py` | Cases, `klt sim` runs, statistics, record writing. |
| `records/<id>/` | Append-only results: `record.md`, `summary.json`, the requests and the per-die raw measurements. |

```sh
python3 sim/cdac-linearity/run.py local            # ideal, planted, parasitic (one die each)
python3 sim/cdac-linearity/run.py batch            # 2000-die population and control, on the fleet
python3 sim/cdac-linearity/run.py record <id>      # reduce _build/reports/ into records/<id>/
python3 -m unittest discover -s sim/tests -p 'test_cdac*.py'   # no PDK needed
```

It runs through `klt sim`, not `harness.cli`, because the population has to go
to the batch fleet. `harness/static.py` computes DNL and INL.

## Method

The array is linear, so one transient per die measures the response of each
bottom-plate group at the floating top plate, `a_g = C_g / (C_total + C_par)`,
and of all groups together, `k = C_total / (C_total + C_par)`. The 1023
transition levels then follow from charge conservation over the switching
tree (see `cdac.py`). The same transient applies five complete switching
states (levels +1, -1, +256, +511, -171 LSB) and compares the simulated
comparator input with the sum of the single-group responses.

Not modelled: switches (settling, charge injection), the comparator
(offset, noise, a voltage-dependent input capacitance), the reference, routing
parasitics other than the one stated linear top-plate capacitor, systematic
gradients, and any extraction. The mismatch figure is the PDK model constant
(1 %-um), not a measurement of silicon.

## Records

| Record | Summary |
|---|---|
| [20261229-n2000-seed41](records/20261229-n2000-seed41/record.md) | 2000 dies: 99.73rd percentile max abs DNL 0.149 LSB, INL 0.191 LSB (endpoint). |
