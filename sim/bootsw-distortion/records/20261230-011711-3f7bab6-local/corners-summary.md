Corners: 45

| switch / tone | worst SFDR (dB) | at | worst THD (dB) | at | best SFDR (dB) | one side: worst SFDR | one side: worst THD |
|---|---|---|---|---|---|---|---|
| `boot_lo` | 97.0 | mos_ff/1.320V/125C | -95.7 | mos_sf/1.080V/125C | 126.6 | 93.0 | -89.4 |
| `boot_ny` | 93.8 | mos_ff/1.320V/125C | -88.8 | mos_ss/1.080V/-40C | 107.0 | 77.4 | -77.4 |
| `ideal_lo` | 188.8 | mos_sf/1.080V/125C | -228.8 | mos_sf/1.200V/125C | 188.8 | 188.8 | -228.7 |
| `ideal_ny` | 184.9 | mos_ss/1.320V/27C | -188.9 | mos_sf/1.320V/125C | 190.1 | 184.9 | -188.9 |
| `nmos_lo` | 6.8 | mos_ss/1.080V/-40C | -15.3 | mos_ss/1.200V/-40C | 17.0 | 6.7 | -9.8 |
| `nmos_ny` | 7.3 | mos_ss/1.080V/-40C | -15.3 | mos_ss/1.080V/-40C | 17.9 | 7.3 | -10.8 |

Smallest per-corner margin of the ideal switch over the bootstrapped one (differential):

- `lo` sfdr_db: 62.2 dB
- `lo` thd_db: 103.1 dB
- `ny` sfdr_db: 79.5 dB
- `ny` thd_db: 85.6 dB

Peak terminal voltage per device over every corner and the whole transient:

| device | vgs | vgd | vds | vgb | vdb | vsb |
|---|---|---|---|---|---|---|
| MS | 1.211 | 1.336 | 1.384 | 1.211 | 1.384 | 0.000 |
| M4 | 1.211 | 1.264 | 1.339 | 1.211 | 1.339 | 0.000 |
| M1 | 1.320 | 1.322 | 1.281 | 1.320 | 1.281 | 0.000 |
| M2 | 1.346 | 1.336 | 1.119 | 1.346 | 1.119 | 0.000 |
| M3 | 1.239 | 1.363 | 1.346 | 1.239 | 1.346 | 0.000 |
| M7 | 1.364 | 1.363 | 1.211 | 1.364 | 1.211 | 0.000 |
| MIP | 1.320 | 1.336 | 1.336 | 1.320 | 1.336 | 0.000 |
| MIN | 1.399 | 1.336 | 1.364 | 1.399 | 1.364 | 0.000 |
| M9 | 1.211 | 1.363 | 1.364 | 1.211 | 1.364 | 0.000 |

All 54 device/terminal pairs stayed within the applied figures (1.5 V for vds and 1.6 V for the other pairs).
