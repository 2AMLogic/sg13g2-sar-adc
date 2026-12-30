# Record 20261230-partial: sibling comparator at ADC conditions

Exploratory. No specification row is claimed. **The grids are incomplete:** the
Spot fleet refused or did not start most shards (shared capacity), and the
remaining work was cancelled. Nothing was run as a local grid.

- DUT: `2AMLogic/sg13g2-comparator` at `2722e6182f2d`, hashes in `reuse.lock.json`.
- Conditions and method limits: [`../../README.md`](../../README.md).
- PDK ihp-sg13g2 0.3.0; ngspice 47; fleet runner klt 0.10.9 where reported.
- Numbers: [`results.json`](results.json), [`summary.md`](summary.md); raw reports `*.json.gz`.

| Grid | Ran | Not run |
|---|---|---|
| control (`ss_125c_1.32v`) | 1 of 1 | - |
| decision/kickback, schematic | 22 of 45 (no `tt` point; `ss` only at 1.32 V) | 23 |
| decision/kickback, extracted | 14 of 45 | 31 |
| trip-point ladder, extracted | 14 of 45 (`fs`, `sf` only) | 31 |
| noise, schematic | 8 of 45 (7 `ss`, 1 `tt`) | 37 |
| noise-off control | 1 of 1 | - |

The points not run are listed by name in `results.json` (`not_run`).

Extra single-corner local probe (`probe_ss_schematic.json.gz`): the schematic
decision deck at `ss_-40c_1.08v`, the slowest point of the sibling's own
regeneration record. ±0.1 mV takes **1.863 ns** (+50 mV: 1.005 ns).

Control: `td_od01_ns` recorded 1.24379 ns, reproduced 1.243794 ns (PASS,
tolerance ±0.5 % fixed before the run).

Noise-off control (`tt_27c_1.20v`): fraction of ones is 0 at every negative
level and 1 at every positive level (the 0 mV level resolves to 1). A first
20-strobe version with zero-amplitude `trnoise` sources hit its 3400 s timeout
with no values; the committed version removes the sources and runs 5 strobes.

The extracted decision deck at ±0.1 mV around **zero** does not follow PR #5's
method, because the extracted netlist has an offset; use its kickback and
+50 mV columns, and the ladder for decision time. A "non-resolving" ladder
point means no decision at trip ±0.1 mV could be measured within one evaluate
phase (3.125 ns): the ladder did not bracket a trip with adjacent levels.
