# sim

Analog testbenches, the PVT-corner harness and its results (ngspice). Nothing
here claims a specification row: the harness smokes say nothing about the
converter, `bootsw-distortion` is an exploratory block-level bench, and
`cdac-linearity` is an exploratory mismatch estimate on an unratified topology.

| Path | What it is |
|---|---|
| `harness/` | The sim-harness-core scaffold extended for IHP SG13G2 (see [harness/README.md](harness/README.md)). Standard library only. |
| `pdk.json` | Where the PDK is and which of its files the harness reads: `cornerMOSlv.lib`, `cornerCAP.lib`, `cornerRES.lib` and the OSDI model libraries. |
| `toolchain.json` | Pinned PDK release and the ngspice / Python floors, checked before any `run`. |
| `smoke-pdk/` | A one-device testbench that proves the harness-to-PDK wiring. Not a design netlist and never evidence: its manifest declares `"disposable": true`, so `run` records nothing for it. |
| `smoke-cap-corners/` | A one-capacitor testbench that shows the MIM capacitor corners change the capacitance the simulator uses. Disposable like `smoke-pdk`: not a design netlist, never recorded. |
| `bootsw-distortion/` | Exploratory distortion and voltage-stress bench for `design/bootsw`, run through `klt sim` (see [its README](bootsw-distortion/README.md)). |
| `cdac-linearity/` | Exploratory DNL / INL of the capacitor DAC array from PDK unit mismatch, run through `klt sim` (see [cdac-linearity/README.md](cdac-linearity/README.md)). |
| `comparator-reuse/` | Exploratory check of the sibling repo's comparator at this ADC's conditions; all 45 points (see [comparator-reuse/README.md](comparator-reuse/README.md)). |
| `tests/` | Hermetic unit tests (`unittest`, also runnable under pytest) plus the PDK- and tool-dependent smoke tests, which skip with an explicit reason when their tools are absent. |

## PDK

The harness looks for the IHP SG13G2 variant directory `ihp-sg13g2` in this
order: `$SG13G2_PDK_PATH`, then `$PDK_ROOT/ihp-sg13g2` (`$PDK` overrides the
variant name), then `sim/pdk.local.json` (git-ignored), then the built-in
search roots (`~/.volare`, `~/.ciel`, `/usr/share/pdk`, `~/share/pdk`, ...).

```sh
export PDK_ROOT=/path/to/pdk-root      # the directory that contains ihp-sg13g2/
```

Two things the install must provide beyond the model files:

- **A release marker.** `.fetched-version` (or `SOURCES`) gives the release
  the toolchain pin (`0.3.0`) is checked against.
- **OSDI model libraries** under `libs.tech/ngspice/osdi/`: `psp103.osdi`,
  `psp103_nqs.osdi` and `r3_cmc.osdi`. SG13G2's PSP103 MOS and r3_cmc resistor
  models are Verilog-A; ngspice loads them with `pre_osdi`, which needs an
  ngspice built with OSDI support. The distro's ngspice-42 does not load
  them: it prints `Library ... couldn't be loaded` and exits 1. Build the
  libraries with `sim/tools/build-osdi.sh` from
  [2AMLogic/sg13g2-comparator](https://github.com/2AMLogic/sg13g2-comparator)
  (the same PDK release) if the install lacks them.

## Running it

From `sim/`:

```sh
python3 -m harness.cli list
python3 -m harness.cli run      smoke-pdk --no-write
python3 -m harness.cli selftest smoke-pdk --corners tt,ff,ss
python3 -m harness.cli run      smoke-cap-corners
```

From the repo root, set `PYTHONPATH=sim` and name the experiment by its path
(`sim/smoke-pdk`), e.g.
`PYTHONPATH=sim python3 -m harness.cli run sim/smoke-pdk --no-write`.

`run` and `selftest` take an experiment directory, `sim/<experiment-slug>/`;
a bare slug is resolved relative to the current directory. Both refuse, before anything is launched, when a corner library or
an OSDI library the decks need is missing, and when the toolchain has drifted
from `toolchain.json` (exit 3; `--allow-toolchain-drift` overrides drift only).

Both smokes are disposable testbenches, so `run` always takes the `--no-write`
path for them: the flag above is redundant, and passing `--subset-reason` (what
admits a reduced grid into the record trail for a design manifest) does not
turn the smoke into a record. The run reports its scratch workspace, exits
with the simulator/check verdict, and writes no record, evidence bundle or
netlist snapshot. See "Disposable testbenches" in
[harness/README.md](harness/README.md).

`smoke-cap-corners` drives one `cap_cmim` with a unit AC current at `cap_ff`,
`tt` and `cap_ss` and derives the capacitance from the node voltage. A plain
`run` passes; `run --sabotage` forces every corner to typical, the three
capacitances agree, and the run exits 1 on the manifest's process-spread
limit; `selftest smoke-cap-corners` makes the same comparison and passes.

A point whose device model ngspice silently dropped (`Unknown model type ...
- ignored`, which ngspice reports as a warning while still exiting 0) is
recorded as **failed**, never as a result.

## Tests

One command, no installs, no PDK:

```sh
python3 -m unittest discover -s sim/tests -p 'test_*.py'
# or, with pytest installed:
python3 -m pytest sim/tests
```

The hermetic tests cover the FFT and DNL/INL graders over synthetic
waveforms (ideal ones, and planted failures: a stuck bit, clipping, a
missing code, a bowed transfer characteristic), the config-driven limits
check, the corner and deck wiring against fake PDK installs, the
`smoke-cap-corners` fixture on synthetic readings (which corners its manifest
selects, which MIM section each deck carries, and that its limits fail a grid
that does not move), the digital
runner's logic with the simulator mocked out, and the recording policy: the
real CLI run against a temporary copy of `smoke-pdk` records nothing with or
without `--subset-reason`, while the same grid under an ordinary manifest is
recorded.

The smoke tests need the PDK and the tools, and **skip** -- with the reason
printed -- when one is missing, so a PDK-free job stays green and says why:

| Missing | Skip reason |
|---|---|
| PDK | `IHP-Open-PDK variant ihp-sg13g2 is not installed (set PDK_ROOT or SG13G2_PDK_PATH, see sim/README.md); the PDK-dependent test was skipped` |
| ngspice | `ngspice is not on PATH; the simulator-dependent test was skipped` |
| ngspice older than the pinned floor | `<exe> is <version>, older than the pinned floor <n> (sim/toolchain.json), and cannot load the PDK's OSDI models; the simulator-dependent test was skipped` |
| OSDI libraries | `the installed PDK lacks OSDI model libraries (<names>); build them under libs.tech/ngspice/osdi (see sim/README.md); the test was skipped` |
| iverilog | `iverilog not found on PATH; the cocotb + Icarus regression was skipped` |
| cocotb | `cocotb is not importable (pip install cocotb); the cocotb + Icarus regression was skipped` |

With everything installed the analog smoke runs `smoke-pdk` through the real
harness: every corner library and OSDI model loads, the harness-owned
`vdd_val` reaches the fragment, the MOS device conducts (a dropped device
would leave the output at the supply), the process corners move the operating
point, and `tt_mismatch` reproduces its operating point for repeated seeds
and varies across different seeds. Each run executes `setseed <seed>`,
`reset`, then `op` so ngspice re-evaluates the model's random expressions
with the chosen seed. Plain `tt` gives the same result across seeds. It also
runs `smoke-cap-corners`: the MIM capacitance it derives from a unit AC
current is positive and ordered low, typical, high across `cap_ff`, `tt` and
`cap_ss`, which the operating point cannot show because it is the same at
every capacitor corner; with every corner forced to typical
(`corners.sabotage`) the three readings agree and that ordering fails. The
digital smoke runs `verification/run.py`.

## Corners and Monte Carlo

A corner is one `LIB` section per device family, in the order MOS, MIM cap,
resistor: `tt` is `mos_tt` / `cap_typ` / `res_typ`; `ff` and `ss` skew every
family; `fs` and `sf` skew only the MOS; `cap_ff` / `cap_ss` and `res_ff` /
`res_ss` skew one passive family. Corner sets: `tt`, `mos` (the default),
`cap`, `res`. For the five MOS corners in `spec_pvt`, including `ff_captyp`
and `ss_captyp`, the harness holds both passives at `cap_typ` and `res_typ`.
For acquisition, add `spec_acquisition` at 125 °C and 1.08 V. It pairs
`mos_ss` with `cap_bcs` and `cap_wcs`, keeping `res_typ` in both cases.
The `spec_mc` population uses the same five bundles with each family's
`_mismatch` section. `smoke-cap-corners` checks that `cap_ff` and `cap_ss`
move a `cap_cmim`.

Every corner has a `_mismatch` twin that enables the PDK's per-instance
local mismatch models. Use `--corners tt_mismatch` for local mismatch at
typical process conditions. It selects `mos_tt_mismatch`,
`cap_typ_mismatch`, and `res_typ_mismatch`. The `mos_mismatch`,
`cap_mismatch`, and `res_mismatch` sets enable local mismatch across
their respective corner sweeps.

For process-variation Monte Carlo, the PDK provides separate typical-mean
statistical sections: `mos_tt_stat`, `cap_typ_stat`, and `res_typ_stat`.
The harness has no built-in corner selection for these sections.
`selftest` uses plain `tt` as its negative control for corner switching.

### Monte Carlo

`mc` draws a seeded local-mismatch population at one PVT point, one
simulation per seed (`--first-seed`, `--first-seed + 1`, ...). From `sim/`:

```sh
python3 -m harness.cli mc smoke-pdk --first-seed 1 --draws 3
python3 -m harness.cli mc smoke-pdk --first-seed 1 --draws 3 --corner tt --negative-control
```

The point is `--corner` (default `tt_mismatch`), `--temp` (default 27) and
`--vdd` (default the manifest's nominal supply); the manifest's corner,
temperature and supply grid is not swept. Each deck runs `setseed <seed>`,
`reset`, then the testbench's analyses. The command refuses, before anything
is simulated, a seed below 1 (ngspice ignores it with only a warning), a
corner without mismatch sections unless `--negative-control` is given, and a
testbench that sets a seed itself.

The output and `summary.json` state the seeds, the draw count, the corner
sections, the failures, and mean, sample standard deviation (n - 1), minimum
and maximum per measure. A failed draw stays in the count and is listed; the
statistics use the successful draws only, the run is marked incomplete and it
exits 1. With `--negative-control` the run also fails unless every measure is
identical across at least two seeds. The manifest's `checks` are not
evaluated.

Every draw keeps its deck and log in `draws/seed-<n>/`. A disposable manifest
(both smokes) or `--no-write` leaves them in the scratch workspace under
`_build/`. Otherwise they go to the `corners/<record-id>/` bundle and the
population is recorded in `records/<record-id>.md`.

Draws run locally (`--jobs` sets how many at once); the command does not
submit to a batch service, so keep populations small on shared hosts. Process
Monte Carlo with the `*_stat` sections is not supported.

## Graders and limits

`harness/dynamic.py` grades a coherently sampled code stream (SNDR, ENOB,
SFDR, THD) and `harness/static.py` grades DNL / INL from transition levels or
a code-density histogram, against an endpoint or a best-fit line. For the
[target specification](../spec/target-spec.md), pass `line="best_fit"` explicitly
and supply `input_range=(-VREF, VREF)` to `analyze_ramp` for rail coverage.
Both graders are pure Python and carry no specification value: a result is checked with
`grade(result, limits)`, where `limits` comes from a JSON file
(`harness.grade.load_limits`). Once issue #1 ratifies the bounds, they become
that file; until then there is no limits file, by design.

A limits file maps each metric to one or more comparisons. The key is the
comparison, and it decides whether a measurement *equal to* the bound passes:

| Key | Passes when | A value equal to the bound |
|---|---|---|
| `min` | `value >= bound` | passes |
| `max` | `value <= bound` | passes |
| `exclusive_max` | `value < bound` | **fails** |
| `max_abs` | `abs(value) <= bound` | passes |

Encode an inequality with the key that matches it: a strict `<` is
`exclusive_max`; a `<=`, or a count that must be zero, is `max`. Writing a
strict inequality as `max` would pass a measurement sitting exactly on the
excluded endpoint. The comparison is exact, with no tolerance on either
side, and an unknown key is refused rather than ignored. As an illustration
of the shape only -- the numbers are the draft row of the top-level README,
not ratified bounds -- `|DNL| < 0.75 LSB` with no missing codes reads:

```json
{
  "dnl_abs_max": {"exclusive_max": 0.75},
  "missing_code_count": {"max": 0}
}
```

A peak `|DNL|` of exactly 0.75 LSB fails that file with one
`exclusive_max` failure naming `dnl_abs_max`, and a missing-code count of
zero passes it.
