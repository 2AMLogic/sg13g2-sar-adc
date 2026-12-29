# 20261229-n2000-seed41: CDAC linearity from unit mismatch

**Exploratory.** The topology is that of the unratified draft in PR #5 (head
d6e0f09). No specification row or T1 item is claimed. The method and what it
does not model are in [../../README.md](../../README.md).

## Setup

| Item | Value |
|---|---|
| Array | two sides, 512 units each: groups 256, 128, ..., 2, 1 plus one termination unit |
| Unit | `cap_cmim` 3 x 3 um, 13.98 fF nominal, one instance per unit |
| Top-plate parasitic | 357.9 fF per side (5 % of 7.16 pF), ideal, to ground. A stated assumption, not extracted |
| Population | `klt sim` `monte_carlo`, n = 2000, seed 41, vary `mismatch`, section `cap_typ_mismatch`, 27 C |
| Control | the same request with section `cap_typ` |
| Tools | ngspice 47, IHP-Open-PDK 0.3.0. Single dies ran locally; population and control on the Spot batch fleet |
| Jobs | population `klt-sim-ff3a5a474c12`, control `klt-sim-97ca465c7604` |

The worker's ngspice 47 is a different build from the local one (`klt` reports
the banner and binary digest mismatch); the PDK stamp and models library match.

## Single dies

| Case | Result | Expected |
|---|---|---|
| Ideal | max abs DNL and INL below 3e-11 LSB (criterion: below 1e-9 LSB) | 0 |
| Planted: +0.5 unit on the MSB group, both sides | endpoint DNL at codes 511 and 512: +0.498534 LSB | 510 x 0.5 / 511.5 = +0.498534 |
| Planted, all other codes | -0.000978 LSB | -0.5 / 511.5 = -0.000978 |

## Mismatch population (LSB; brackets are 95 % confidence intervals)

Means and standard deviations: bootstrap intervals. Quantiles: order-statistic
intervals. Differential LSB = 2.34375 mV.

| Per-die statistic | mean | std. dev. | 95th pct. | 99.73rd pct. | largest |
|---|---|---|---|---|---|
| max abs DNL, endpoint | 0.0555 [0.0543, 0.0566] | 0.0266 [0.0255, 0.0277] | 0.106 [0.103, 0.110] | 0.149 [0.144, 0.215] | 0.215 |
| max abs INL, endpoint | 0.0855 [0.0842, 0.0869] | 0.0303 [0.0293, 0.0313] | 0.140 [0.136, 0.144] | 0.191 [0.174, 0.216] | 0.216 |
| max abs DNL, best fit | 0.0554 [0.0543, 0.0566] | 0.0266 [0.0255, 0.0277] | see `summary.json` | 0.149 [0.143, 0.215] | 0.215 |
| max abs INL, best fit | 0.0803 [0.0790, 0.0816] | 0.0292 [0.0282, 0.0302] | see `summary.json` | 0.176 [0.168, 0.215] | 0.215 |

No die has a missing code. With 2000 dies the 99.73rd percentile rests on about
five dies, so its upper bound is the sample maximum.

## Comparison with the hand calculation

PDK matching constant 1 %-um on a 9 um^2 plate: sigma_u = 0.01 / 3 = 0.333 %.

| Quantity | Hand | Simulated |
|---|---|---|
| sigma(DNL) at the worst code (511), endpoint | sqrt(511/2) x sigma_u = 0.0533 | 0.0536 [0.0519, 0.0552] |
| sigma(INL) at the worst code (511), endpoint | 0.0533 | 0.0536 [0.0519, 0.0552] |
| 99.73rd pct. max abs DNL, best fit (PR #5 `calc.py`) | 0.162 | 0.149 [0.143, 0.215] |
| 99.73rd pct. max abs INL, best fit (PR #5 `calc.py`) | 0.182 | 0.176 [0.168, 0.215] |

PR #5's figures come from a behavioural model built on the same PDK constant.
Agreement checks the netlist and the method, not silicon.

**Independent draws.** Over the population, the relative sigma of a weight-W
group divided by sigma_u / sqrt(W) lies between 0.97 and 1.04 for all 20 groups
(W from 1 to 256; 95 % half-width about 3 %). Per group: `summary.json`,
`mismatch.groups`.

**Negative control.** Without the mismatch section, every raw measurement is
identical across the 2000 dies (peak-to-peak 0 V).

## Top-plate parasitic (5 % of the side capacitance)

| Quantity | Result |
|---|---|
| Attenuation at the comparator input | 0.952381 (-0.42 dB); hand 1 / 1.05 = 0.952381 |
| Change in code-transfer gain | -1e-9 (none, within numerical error) |

The parasitic scales the comparator input, and so the voltage available against
comparator noise and offset. It does not move the code transition levels, so it
is not a converter gain error. This holds for a linear capacitor and this
single-array, bottom-plate-sampled topology only.

In the population, code-transfer gain has a standard deviation of 0.0056 %.

## Reading

At the PDK model constant, the 14 fF unit leaves max abs DNL and INL near or
below 0.2 LSB at the 99.73rd percentile from random mismatch alone. PR #5 plans
with twice that constant; to first order the linearity figures double. This says
nothing about gradients, routing, switches or the comparator, and does not by
itself establish that 14 fF is large enough for the converter.
