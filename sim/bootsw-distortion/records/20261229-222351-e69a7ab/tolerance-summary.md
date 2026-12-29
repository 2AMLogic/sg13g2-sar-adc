Corners: 1

| switch / tone | worst SFDR (dB) | at | worst THD (dB) | at | best SFDR (dB) | one side: worst SFDR | one side: worst THD |
|---|---|---|---|---|---|---|---|
| `boot_lo` | 123.1 | mos_tt/1.200V/27C | -123.1 | mos_tt/1.200V/27C | 123.1 | 90.8 | -90.8 |
| `boot_ny` | 102.8 | mos_tt/1.200V/27C | -102.8 | mos_tt/1.200V/27C | 102.8 | 70.7 | -70.7 |
| `ideal_lo` | 188.7 | mos_tt/1.200V/27C | -229.2 | mos_tt/1.200V/27C | 188.7 | 188.7 | -229.3 |
| `ideal_ny` | 187.6 | mos_tt/1.200V/27C | -200.8 | mos_tt/1.200V/27C | 187.6 | 187.6 | -200.8 |
| `nmos_lo` | 11.4 | mos_tt/1.200V/27C | -17.1 | mos_tt/1.200V/27C | 11.4 | 11.4 | -13.8 |
| `nmos_ny` | 12.1 | mos_tt/1.200V/27C | -20.1 | mos_tt/1.200V/27C | 12.1 | 11.6 | -13.8 |

Smallest per-corner margin of the ideal switch over the bootstrapped one (differential):

- `lo` sfdr_db: 65.6 dB
- `lo` thd_db: 106.1 dB
- `ny` sfdr_db: 84.8 dB
- `ny` thd_db: 98.1 dB

Peak terminal voltage per device over every corner and the whole transient:

| device | vgs | vgd | vds | vgb | vdb | vsb |
|---|---|---|---|---|---|---|
| MS | 1.205 | 1.272 | 1.190 | **2.276** | 1.204 | 1.185 |
| M1 | 1.200 | 1.217 | 1.183 | 1.200 | 1.183 | 0.000 |
| M2 | 1.306 | 1.272 | 1.078 | 1.306 | 1.078 | 0.000 |
| M3 | 1.161 | 1.245 | 1.306 | 1.161 | 1.306 | 0.000 |
| M4 | 1.205 | 1.129 | 1.411 | **2.276** | 1.183 | 1.185 |
| M7 | 1.273 | 1.272 | **1.728** | 1.200 | **2.276** | 1.105 |
| M8 | 1.200 | 1.201 | 1.105 | 1.200 | 1.105 | 0.000 |
| MIP | 1.200 | 1.424 | 1.424 | 1.200 | 1.424 | 0.000 |
| MIN | 1.498 | 1.424 | 1.240 | 1.200 | 1.233 | 1.183 |
| M9 | 1.129 | 1.245 | 1.240 | **2.276** | 1.233 | 1.183 |

Bold exceeds its limit (1.6 V; 1.5 V for vds).

Excesses:

| device | pair | peak (V) | limit (V) | worst corner | corners over |
|---|---|---|---|---|---|
| MS | vgb | 2.276 | 1.6 | mos_tt/1.200V/27C | 1 / 1 |
| M4 | vgb | 2.276 | 1.6 | mos_tt/1.200V/27C | 1 / 1 |
| M7 | vds | 1.728 | 1.5 | mos_tt/1.200V/27C | 1 / 1 |
| M7 | vdb | 2.276 | 1.6 | mos_tt/1.200V/27C | 1 / 1 |
| M9 | vgb | 2.276 | 1.6 | mos_tt/1.200V/27C | 1 / 1 |
