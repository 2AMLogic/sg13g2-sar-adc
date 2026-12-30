# Bootstrapped input switch: distortion and voltage stress

**Exploratory.** The operating conditions are the draft ones of PR #5 at
`7e3a20e`, which is not merged. No specification row is claimed, ratified or
changed. Repeat the affected runs if the ratified conditions differ. Starting
before ratification rests on the `proceed` decision recorded on issue #42
(auto-selected, not an operator ruling).

Design under test: [`design/bootsw/bootsw.spice`](../../design/bootsw/bootsw.spice).
The [baseline](records/20261229-222351-e69a7ab.md) covers 38 PVT points.
The [isolated-well switch record](records/20261230-011711-3f7bab6-local.md)
covers all 45 locally and compares both tones against the baseline. Fleet
confirmation is pending on #50.

## Switch

MS and M4 sample in series. They share a gate and an isolated p-well tied to
their common source, `b`. During track, the 2 pF bootstrap capacitor lifts
the gate with the signal while the well follows the source. During hold, M1
grounds the well. M7 now discharges the gate directly to `b`, with its gate
driven by `e`. The former M7/M8 stack placed a grounded-body drain on the
boosted gate. MIP and M9 are sized to switch `e` between VDD and `b`.

The PDK's `isolbox b vdd 0` models both junctions of the isolated well.
The 20 µm square is an assumed geometry for this schematic. The physical
implementation needs the enclosing nBuLay and NWell ring at VDD, the p-well
contacts at `b`, and M1's body in the grounded substrate. See sections 6.5
and 6.6 of the [SG13G2 layout rules at the simulated PDK release](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/v0.3.0/ihp-sg13g2/libs.doc/doc/SG13G2_os_layout_rules.pdf).

## Method

| Item | Value |
|---|---|
| What is sampled | Voltage on the sampling capacitor (the switch output, a CDAC bottom plate), differential `p - n` |
| When | 25 ns after the start of each 100 ns period, while the input switch is still on. This stands for bottom-plate sampling: an **ideal** top-plate switch opens at this instant |
| Top-plate switch | Ideal: the top plate is tied to an ideal `VDD/2` source |
| Clock drive | Ideal: `clk` / `clkb` sources, 0 to `VDD`, 100 ps edges. `clk` falls 0.1 ns after the sampling instant |
| Rate and track window | 10 MS/s, 25 ns (4 clocks at 160 MHz) |
| Source | Differential sine, 100 ohm in series with each side, common mode `VDD/2`, -1 dBFS of `+/-VDD` |
| Load | 512 x 13.98 fF = 7.158 pF per side, ideal capacitor |
| Record | 64 samples after 4 discarded, coherent, no window |
| Tone bins | 3 (469 kHz) and 31 (4.844 MHz, near Nyquist) |
| Hold phase | From 40 to 90 ns the sampled node is driven to 0 or `VDD`, alternating between periods and opposite on the two sides, through a 100 ohm ideal switch |
| Controls | `ideal`: a 50 ohm constant-resistance switch (numerical floor). `nmos`: the baseline single NMOS (40 um / 0.13 um), gate driven 0 to `VDD` |
| Grid | `mos_tt/ss/ff/sf/fs` x -40/27/125 C x 1.08/1.20/1.32 V = 45 points |
| Devices | `sg13_lv` MOS and a 20 µm × 20 µm PDK `isolbox` at `dio_tt` (the isolation model has no statistical parameters) |
| FFT | `sim/harness/dynamic.py` (`analyze`, voltages scaled to a 10-bit code axis without rounding) |

**Not included:** transient noise, device mismatch, layout parasitics, the
bootstrap capacitor's own model (it is an ideal 2 pF), a real clock driver and
a real top-plate switch. Charge injection of the top-plate switch is therefore
not measured. The two sides are identical, so even harmonics cancel exactly in
the differential result; the "one side" columns show what is there before
cancellation.

The terminal-voltage check takes the maximum and minimum of every
terminal-pair voltage of every switch MOS over the whole transient (start-up,
track and hold), in both sides and both tones. `vdd`, `clk` and `clkb` are
ideal, so overshoot from supply or clock wiring is not seen.

### Limits used

| Limit | Source in the PDK | Applied to |
|---|---|---|
| 1.6 V | `VGS_MAX`, `VGD_MAX`, `VGB_MAX`, `VDS_MAX`, `VDB_MAX`, `VSB_MAX` in the model cards of `sg13g2_moslv_parm.lib` | vgs, vgd, vgb, vdb, vsb |
| 1.5 V | "Maximum drain-source voltage" in the same file's header | vds |

These are model-file statements, not a published reliability rating. The
simulator does not enforce them (`SWSOA = 0`).

The first record finds devices above these figures. Resolving or accepting the
excesses is tracked in
[issue #50](https://github.com/2AMLogic/sg13g2-sar-adc/issues/50).

## Running it

```sh
python3 bench.py generate      # tb_bootsw*.spice and request-*.json
klt sim request-pvt.json --backend batch --max-units-per-job 8 --max-concurrent-jobs 1 --wait-for-capacity 600 \
    -o OUT --report-out OUT/report.json
klt sim request-tight.json --backend local -o OUT2 --report-out OUT2/report.json
python3 bench.py analyze OUT/report.json
```

`request-tight.json` runs the nominal corner with second-order Gear integration,
a 25 ps maximum step and `reltol=1e-6`. The grid uses the default trapezoidal
method, 100 ps and `1e-5`. With the isolated-well switch, ngspice 47 stopped
at 2.3253 µs with the tighter settings and trapezoidal integration.

`analyze` reads plain or gzip-compressed reports. The numbered voltage probes
depend on the device order and connections in the simulated netlist. Keep a
copy named `bootsw.spice` alongside each archived report. The analyzer uses
that copy when present and otherwise uses the design under test. Pass
`--design PATH` to analyze a report stored separately from its netlist.
