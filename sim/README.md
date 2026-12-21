# sim

Analog testbenches, the PVT-corner harness and its results (ngspice). Nothing
here is evidence about the ADC yet: the only experiment is a harness smoke,
and its numbers say nothing about the specification.

| Path | What it is |
|---|---|
| `harness/` | The sim-harness-core scaffold extended for IHP SG13G2 (see [harness/README.md](harness/README.md)). Standard library only. |
| `pdk.json` | Where the PDK is and which of its files the harness reads: `cornerMOSlv.lib`, `cornerCAP.lib`, `cornerRES.lib` and the OSDI model libraries. |
| `toolchain.json` | Pinned PDK release and the ngspice / Python floors, checked before any `run`. |
| `smoke-pdk/` | A one-device testbench that proves the harness-to-PDK wiring. Not a design netlist and never evidence: its manifest declares `"disposable": true`, so `run` records nothing for it. |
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
```

From the repo root, set `PYTHONPATH=sim` and name the experiment by its path
(`sim/smoke-pdk`), e.g.
`PYTHONPATH=sim python3 -m harness.cli run sim/smoke-pdk --no-write`.

`run` and `selftest` take an experiment directory, `sim/<experiment-slug>/`;
a bare slug is resolved relative to the current directory. Both refuse, before anything is launched, when a corner library or
an OSDI library the decks need is missing, and when the toolchain has drifted
from `toolchain.json` (exit 3; `--allow-toolchain-drift` overrides drift only).

`smoke-pdk` is a disposable testbench, so `run` always takes the `--no-write`
path for it: the flag above is redundant, and passing `--subset-reason` (what
admits a reduced grid into the record trail for a design manifest) does not
turn the smoke into a record. The run reports its scratch workspace, exits
with the simulator/check verdict, and writes no record, evidence bundle or
netlist snapshot. See "Disposable testbenches" in
[harness/README.md](harness/README.md).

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
check, the corner and deck wiring against fake PDK installs, the digital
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
with the chosen seed. Plain `tt` gives the same result across seeds. The
digital smoke runs `verification/run.py`.

## Corners and Monte Carlo

A corner is one `LIB` section per device family, in the order MOS, MIM cap,
resistor: `tt` is `mos_tt` / `cap_typ` / `res_typ`; `ff` and `ss` skew every
family; `fs` and `sf` skew only the MOS; `cap_ff` / `cap_ss` and `res_ff` /
`res_ss` skew one passive family. Corner sets: `tt`, `mos` (the default),
`cap`, `res`.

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
A Monte Carlo runner that records seeds and the number of draws remains
future work.

## Graders and limits

`harness/dynamic.py` grades a coherently sampled code stream (SNDR, ENOB,
SFDR, THD) and `harness/static.py` grades DNL / INL from transition levels or
a code-density histogram, against an endpoint or a best-fit line. Both are
pure Python and carry no specification value: a result is checked with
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
