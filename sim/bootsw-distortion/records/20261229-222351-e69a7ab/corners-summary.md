Corners: 38

| switch / tone | worst SFDR (dB) | at | worst THD (dB) | at | best SFDR (dB) | one side: worst SFDR | one side: worst THD |
|---|---|---|---|---|---|---|---|
| `boot_lo` | 111.2 | mos_ff/1.080V/125C | -110.2 | mos_ff/1.080V/125C | 129.8 | 85.1 | -85.1 |
| `boot_ny` | 93.6 | mos_ss/1.080V/-40C | -93.6 | mos_ss/1.080V/-40C | 109.8 | 65.0 | -65.0 |
| `ideal_lo` | 188.8 | mos_fs/1.320V/-40C | -228.9 | mos_fs/1.080V/27C | 188.8 | 188.8 | -228.8 |
| `ideal_ny` | 185.2 | mos_sf/1.200V/-40C | -186.9 | mos_ff/1.320V/125C | 191.5 | 185.2 | -186.9 |
| `nmos_lo` | 6.8 | mos_ss/1.080V/-40C | -15.5 | mos_sf/1.200V/-40C | 17.0 | 6.7 | -9.8 |
| `nmos_ny` | 7.3 | mos_ss/1.080V/-40C | -15.3 | mos_ss/1.080V/-40C | 17.9 | 7.3 | -10.8 |

Smallest per-corner margin of the ideal switch over the bootstrapped one (differential):

- `lo` sfdr_db: 58.9 dB
- `lo` thd_db: 99.5 dB
- `ny` sfdr_db: 77.6 dB
- `ny` thd_db: 80.9 dB

Peak terminal voltage per device over every corner and the whole transient:

| device | vgs | vgd | vds | vgb | vdb | vsb |
|---|---|---|---|---|---|---|
| MS | 1.325 | 1.398 | 1.319 | **2.508** | 1.324 | 1.307 |
| M1 | 1.320 | 1.347 | 1.305 | 1.320 | 1.305 | 0.000 |
| M2 | 1.438 | 1.399 | 1.190 | 1.438 | 1.190 | 0.000 |
| M3 | 1.281 | 1.370 | 1.438 | 1.281 | 1.438 | 0.000 |
| M4 | 1.325 | 1.243 | **1.566** | **2.508** | 1.305 | 1.307 |
| M7 | 1.400 | 1.399 | **1.914** | 1.320 | **2.508** | 1.292 |
| M8 | 1.320 | 1.322 | 1.292 | 1.320 | 1.292 | 0.000 |
| MIP | 1.320 | 1.575 | **1.575** | 1.320 | 1.575 | 0.000 |
| MIN | **1.649** | 1.575 | 1.365 | 1.320 | 1.357 | 1.305 |
| M9 | 1.243 | 1.370 | 1.365 | **2.508** | 1.357 | 1.305 |

Bold exceeds its limit (1.6 V; 1.5 V for vds).

Excesses:

| device | pair | peak (V) | limit (V) | worst corner | corners over |
|---|---|---|---|---|---|
| MS | vgb | 2.508 | 1.6 | mos_sf/1.320V/-40C | 38 / 38 |
| M4 | vds | 1.566 | 1.5 | mos_sf/1.320V/-40C | 10 / 38 |
| M4 | vgb | 2.508 | 1.6 | mos_sf/1.320V/-40C | 38 / 38 |
| M7 | vds | 1.914 | 1.5 | mos_sf/1.320V/-40C | 37 / 38 |
| M7 | vdb | 2.508 | 1.6 | mos_sf/1.320V/-40C | 38 / 38 |
| MIP | vds | 1.575 | 1.5 | mos_ss/1.320V/27C | 9 / 38 |
| MIN | vgs | 1.649 | 1.6 | mos_tt/1.320V/-40C | 9 / 38 |
| M9 | vgb | 2.508 | 1.6 | mos_sf/1.320V/-40C | 38 / 38 |
