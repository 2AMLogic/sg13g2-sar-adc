# Bootstrapped input switch: distortion and voltage stress

**Exploratory.** The operating conditions are the draft ones of PR #5 at
`7e3a20e`, which is not merged. No specification row is claimed, ratified or
changed. Repeat the affected runs if the ratified conditions differ. Starting
before ratification rests on the `proceed` decision recorded on issue #42
(auto-selected, not an operator ruling).

Design under test: [`design/bootsw/bootsw.spice`](../../design/bootsw/bootsw.spice).
Results are under [`records/`](records/). The current grid record is
[`20261230-025323-25e1dbc`](records/20261230-025323-25e1dbc.md) (all 45 points);
it supersedes the 38-point record `20261229-222351-e69a7ab`.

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
| Controls | `ideal`: a 50 ohm constant-resistance switch (numerical floor). `nmos`: the main device (40 um / 0.13 um) alone, gate driven 0 to `VDD` |
| Grid | `mos_tt/ss/ff/sf/fs` x -40/27/125 C x 1.08/1.20/1.32 V = 45 points |
| Devices | `sg13_lv` only |
| FFT | `sim/harness/dynamic.py` (`analyze`, voltages scaled to a 10-bit code axis without rounding) |

**Not included:** transient noise, device mismatch, layout parasitics, the
bootstrap capacitor's own model (it is an ideal 2 pF), a real clock driver and
a real top-plate switch. Charge injection of the top-plate switch is therefore
not measured. The two sides are identical, so even harmonics cancel exactly in
the differential result; the "one side" columns show what is there before
cancellation.

The terminal-voltage check takes the maximum and minimum of every
terminal-pair voltage of every switch device over the whole transient (start-up,
track and hold), in both sides and both tones. `vdd`, `clk` and `clkb` are
ideal, so overshoot from supply or clock wiring is not seen.

### Limits used

| Limit | Source in the PDK | Applied to |
|---|---|---|
| 1.6 V | `VGS_MAX`, `VGD_MAX`, `VGB_MAX`, `VDS_MAX`, `VDB_MAX`, `VSB_MAX` in the model cards of `sg13g2_moslv_parm.lib` | vgs, vgd, vgb, vdb, vsb |
| 1.5 V | "Maximum drain-source voltage" in the same file's header | vds |

These are model-file statements, not a published reliability rating. The
simulator does not enforce them (`SWSOA = 0`).

The records find devices above these figures. Resolving or accepting the
excesses is tracked in
[issue #50](https://github.com/2AMLogic/sg13g2-sar-adc/issues/50).

## Running it

```sh
python3 bench.py generate      # tb_bootsw*.spice and request-*.json
klt sim request-pvt.json --max-units-per-job 8 --wait-for-capacity 600 \
    -o OUT --report-out OUT/report.json
klt sim request-tight.json --backend local -o OUT2 --report-out OUT2/report.json
python3 bench.py analyze OUT/report.json
```

`request-tight.json` is the single nominal corner with a 25 ps maximum step and
`reltol=1e-6` (the grid uses 100 ps and `1e-5`). `reltol=1e-7` aborts with
`timestep too small`.

`analyze` also reads the `.json.gz` files under `records/`.
