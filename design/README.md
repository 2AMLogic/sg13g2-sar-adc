# design

Analog design sources: schematics (xschem), netlists and netlist generators.
No xschem schematic is drawn yet.

| Path | What it is |
|---|---|
| `bootsw/bootsw.spice` | Bootstrapped input sampling switch (`sg13_lv`), a hand-written SPICE subcircuit. Exploratory; characterized by [`sim/bootsw-distortion/`](../sim/bootsw-distortion/README.md). |
| `cdac/gen_cdac.py` | Writes the differential capacitor-DAC array netlist, one `cap_cmim` instance per unit. Exploratory: see [../sim/cdac-linearity](../sim/cdac-linearity/README.md). |
| `comparator-sibling/` | `2AMLogic/sg13g2-comparator` netlists (schematic and extracted), vendored verbatim and pinned in [`../reuse.lock.json`](../reuse.lock.json). Under evaluation, not adopted: see [DR-0002](../spec/decision-records/DR-0002-comparator-reuse.md). |
