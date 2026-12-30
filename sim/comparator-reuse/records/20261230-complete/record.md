# Record 20261230-complete: the points not run in 20261230-partial

Exploratory. No specification row is claimed. This record adds to
[`20261230-partial`](../20261230-partial/record.md), which stays as written; its
statement that the grids are incomplete is superseded here because the Spot
fleet later ran the remaining points.

- DUT, conditions and method limits: as in the partial record and
  [`../../README.md`](../../README.md). Same benches; the `request-*-rest.json`
  requests only `exclude` the points already run.
- Fleet runner klt 0.10.9, ngspice 47. No grid was run locally.
- The raw reports here hold only the newly run points. `results.json` and
  `summary.md` merge them with the partial record:

```sh
python3 bench.py analyze records/20261230-complete --prior records/20261230-partial
```

| Grid | Partial record | This record | Total |
|---|---|---|---|
| decision/kickback, schematic | 22 | 23 | 45 of 45 |
| decision/kickback, extracted | 14 | 31 | 45 of 45 |
| trip-point ladder, extracted | 14 | 31 | 45 of 45 |
| noise, schematic | 8 | 37 | 45 of 45 |

The control and the noise-off negative control were not rerun.

## What the full grids show

- Schematic, ±0.1 mV: 0.894 to 1.863 ns; over 1.7 ns at `ss_-40c_1.08v`
  (1.863 ns) and `ss_27c_1.08v` (1.7004 ns).
- Extracted, trip ±0.1 mV: 20 points resolve, at 2.14 to 3.01 ns, all over
  1.7 ns; 25 do not resolve.
- Extracted, +50 mV: 44 points resolve, at 1.41 to 2.94 ns, 37 of them over
  1.7 ns. `ss_-40c_1.08v` does not resolve.
- Noise, schematic: 1.128 to 1.514 mV rms, mean 1.318 mV.

## Caveats on these reports

- Each batch report carries `batch_ngspice_init_unverified`: the workers do not
  confirm that `set measureprec=12` / `numdgt=12` was applied.
- Some units needed ngspice's DC homotopy recovery, and a few report a failed
  dynamic gmin stepping (`nonconvergence`) before going on to produce values.
- A `.meas` that finds no decision makes its unit `error`; the extracted grids
  have many, so their fleet jobs end `failed`. No unit was lost.
- The `ss_-40c_1.08v` schematic point, a local single-corner probe in the
  partial record, is now also a graded batch point (same 1.863 ns).
