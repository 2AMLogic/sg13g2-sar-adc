**Exploratory** results (draft conditions of PR #5 at 7e3a20e); no specification row is claimed.

Corners: 45

| switch / tone | worst SFDR (dB) | at | worst THD (dB) | at | best SFDR (dB) | one side: worst SFDR | one side: worst THD |
|---|---|---|---|---|---|---|---|
| `boot_lo` | 111.2 | mos_ff/1.080V/125C | -110.2 | mos_ff/1.080V/125C | 129.8 | 85.1 | -85.1 |
| `boot_ny` | 93.6 | mos_ss/1.080V/-40C | -93.6 | mos_ss/1.080V/-40C | 109.8 | 65.0 | -65.0 |
| `ideal_lo` | 188.8 | mos_fs/1.320V/-40C | -228.9 | mos_ss/1.200V/27C | 188.8 | 188.8 | -228.8 |
| `ideal_ny` | 185.2 | mos_sf/1.200V/-40C | -186.9 | mos_ff/1.320V/125C | 193.6 | 185.2 | -186.9 |
| `nmos_lo` | 6.8 | mos_ss/1.080V/-40C | -15.3 | mos_ss/1.200V/-40C | 17.0 | 6.7 | -9.8 |
| `nmos_ny` | 7.3 | mos_ss/1.080V/-40C | -15.3 | mos_ss/1.080V/-40C | 17.9 | 7.3 | -10.8 |

Smallest per-corner margin of the ideal switch over the bootstrapped one (differential):

- `lo` sfdr_db: 58.9 dB
- `lo` thd_db: 99.5 dB
- `ny` sfdr_db: 77.6 dB
- `ny` thd_db: 80.9 dB

Peak terminal voltage per device over every corner and the whole transient:

| device | vgs | vgd | vds | vgb | vdb | vsb |
|---|---|---|---|---|---|---|
| MS | 1.329 | 1.403 | 1.331 | **2.509** | 1.324 | 1.307 |
| M1 | 1.320 | 1.347 | 1.305 | 1.320 | 1.305 | 0.000 |
| M2 | 1.444 | 1.403 | 1.191 | 1.444 | 1.191 | 0.000 |
| M3 | 1.281 | 1.374 | 1.444 | 1.281 | 1.444 | 0.000 |
| M4 | 1.329 | 1.243 | **1.583** | **2.509** | 1.305 | 1.307 |
| M7 | 1.403 | 1.403 | **1.933** | 1.320 | **2.509** | 1.292 |
| M8 | 1.320 | 1.322 | 1.292 | 1.320 | 1.292 | 0.000 |
| MIP | 1.320 | **1.605** | **1.605** | 1.320 | **1.605** | 0.000 |
| MIN | **1.672** | **1.605** | 1.368 | 1.320 | 1.360 | 1.305 |
| M9 | 1.243 | 1.374 | 1.368 | **2.509** | 1.360 | 1.305 |

Bold exceeds its limit (1.6 V; 1.5 V for vds).

Excesses:

| device | pair | peak (V) | limit (V) | worst corner | corners over |
|---|---|---|---|---|---|
| MS | vgb | 2.509 | 1.6 | mos_ss/1.320V/-40C | 45 / 45 |
| M4 | vds | 1.583 | 1.5 | mos_ss/1.320V/-40C | 11 / 45 |
| M4 | vgb | 2.509 | 1.6 | mos_ss/1.320V/-40C | 45 / 45 |
| M7 | vds | 1.933 | 1.5 | mos_ss/1.320V/-40C | 44 / 45 |
| M7 | vdb | 2.509 | 1.6 | mos_ss/1.320V/-40C | 45 / 45 |
| MIP | vgd | 1.605 | 1.6 | mos_ss/1.320V/-40C | 1 / 45 |
| MIP | vds | 1.605 | 1.5 | mos_ss/1.320V/-40C | 10 / 45 |
| MIP | vdb | 1.605 | 1.6 | mos_ss/1.320V/-40C | 1 / 45 |
| MIN | vgs | 1.672 | 1.6 | mos_ss/1.320V/-40C | 10 / 45 |
| MIN | vgd | 1.605 | 1.6 | mos_ss/1.320V/-40C | 1 / 45 |
| M9 | vgb | 2.509 | 1.6 | mos_ss/1.320V/-40C | 45 / 45 |

