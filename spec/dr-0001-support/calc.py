#!/usr/bin/env python3
"""Reproducible arithmetic behind spec/target-spec.md and DR-0001.

Every derived number quoted in the target spec (LSB, noise budget, kT/C floor,
CDAC mismatch 3-sigma statistics, switching energy, FoM, timing and jitter
budgets, area estimate) is printed by this file. Standard library only;
deterministic (fixed seed). Run from the repository root:

    python3 spec/dr-0001-support/calc.py

PDK constants quoted here are read from IHP-Open-PDK v0.3.0
(ihp-sg13g2), libs.tech/ngspice/models:
  capacitors_mod.lib            cap_carea = 1.5 fF/um^2 (cornerCAP.lib cap_typ),
                                CJSW = 40 aF/um (perimeter), series R = 55 mOhm
  capacitors_mod_mismatch.lib   scale = 1 + (agauss(1, 0.01, sigma) - 1)
                                             / sqrt(l*w*1e12)
                                -> sigma(dC/C) = A_C / sqrt(A[um^2]),
                                   A_C = 1.0 %-um
"""

from __future__ import annotations

import math
import random
import statistics

N_BITS = 10
CODES = 1 << N_BITS
VDD = 1.20
VDD_LO, VDD_HI = 1.08, 1.32
VREF = VDD  # VREFP - VREFN, nominal, ratiometric to VDD
LSB = 2 * VREF / CODES  # differential LSB
K_B = 1.380649e-23
T_HOT = 125 + 273.15

CAP_AREA_DENSITY_FF_PER_UM2 = 1.5
CAP_PERIMETER_FF_PER_UM = 0.04  # CJSW = 40 aF/um
A_C_PDK_PERCENT_UM = 1.0  # PDK model constant
A_C_PLAN_PERCENT_UM = 2.0  # 2x derated planning constant
PLATE_SIDE_UM = 3.0
UNITS_PER_SIDE = 1 << (N_BITS - 1)
F_S = 10e6
F_S_STRETCH = 25e6
CLOCK_MULTIPLE = 16
SAMPLE_CYCLES = 4
SOURCE_OHM = 100.0  # per input
SWITCH_AND_WIRE_OHM = 300.0  # allocated maximum over input and PVT
TRACK_PARASITIC_F = 0.30e-12  # switch and routing per side
HALF_LSB_TIME_CONSTANTS = math.log(2 * CODES)  # settling from a full-scale step
P_TARGET = 1.2e-3
P_STRETCH = 0.6e-3
FOM_TARGET_FJ = 250.0
ENOB_TARGET = 9.0
ENOB_STRETCH = 9.4
SNDR_TARGET_DB = 56.0
AREA_TARGET_MM2 = 0.08
AREA_STRETCH_MM2 = 0.045
DNL_TARGET = 0.75
INL_TARGET = 1.0
DNL_MISMATCH_SHARE = 0.50
INL_MISMATCH_SHARE = 0.70
COMP_DECISION_NS_50MV = 0.85  # sg13g2-comparator, worst of 45 PVT points
COMP_DECISION_BOUND_NS = 1.7  # Comparator design target
# Grading condition of the dynamic rows: -1 dBFS stimulus, lowest supply (VREF = VDD).
STIMULUS_DBFS = -1.0
# Noise bounds from the spec rows, target and stretch.
COMP_NOISE_V = {"target": 0.50e-3, "stretch": 0.30e-3}
JITTER_S = {"target": 20e-12, "stretch": 5e-12}
SFDR_DB = {"target": 66.0, "stretch": 72.0}
MC_PERCENTILE = 0.9973
MC_SAMPLES = 20000
MC_SEED = 20261215

IDEAL_T = [k - CODES // 2 for k in range(1, CODES)]  # ideal transition levels, LSB
MEAN_T = statistics.fmean(IDEAL_T)
SS_T = sum((t - MEAN_T) ** 2 for t in IDEAL_T)


def enob_to_sndr_db(enob: float) -> float:
    return 6.02 * enob + 1.76


def sndr_db_to_enob(db: float) -> float:
    return (db - 1.76) / 6.02


def cap_ff(side_um_value: float) -> float:
    return (
        CAP_AREA_DENSITY_FF_PER_UM2 * side_um_value**2
        + 4 * CAP_PERIMETER_FF_PER_UM * side_um_value
    )


def hot_wcs_array_f(side_um: float) -> float:
    """Per-side cap_cmim array at cap_wcs and 125 C (cornerCAP.lib, cmim_core)."""
    # cap_wcs scales CJ alone. CJSW stays at 40 aF/um.
    unit_ff = cap_ff(side_um) + 0.1 * CAP_AREA_DENSITY_FF_PER_UM2 * side_um**2
    delta_c = T_HOT - (27 + 273.15)
    return UNITS_PER_SIDE * unit_ff * 1e-15 * (1 + 3.6e-6 * delta_c + 2e-9 * delta_c**2)


def max_acquisition_load_f(sample_rate_hz: float, path_ohm: float) -> float:
    """Maximum total track capacitance per side for half-LSB RC settling."""
    track_s = SAMPLE_CYCLES / (CLOCK_MULTIPLE * sample_rate_hz)
    return track_s / (HALF_LSB_TIME_CONSTANTS * path_ohm)


def h(title: str) -> None:
    print(f"\n== {title}")


def signal_rms_lsb() -> float:
    """rms of the graded sine in differential LSB (independent of VREF)."""
    return (CODES / 2) * 10 ** (STIMULUS_DBFS / 20) / math.sqrt(2)


def ktc_noise_v(c_side: float) -> float:
    """Differential sampling noise (V rms) of two arrays of c_side farads at 125 C."""
    return math.sqrt(2 * K_B * T_HOT / c_side)


def noise_budget(c_side: float) -> dict:
    """Noise budget at the graded amplitude and the lowest VREF, where an LSB is smallest.

    kT/C takes its actual value; the rest is split in equal power between comparator,
    clock jitter and reference-plus-distortion.
    """
    lsb_lo = 2 * VDD_LO / CODES
    ktc_lsb = ktc_noise_v(c_side) / lsb_lo
    out = {"lsb_lo": lsb_lo, "ktc_lsb": ktc_lsb}
    for name, sndr in (
        ("target", SNDR_TARGET_DB),
        ("stretch", enob_to_sndr_db(ENOB_STRETCH)),
    ):
        total_sq = (signal_rms_lsb() / 10 ** (sndr / 20)) ** 2 - 1 / 12
        share_lsb = math.sqrt((total_sq - ktc_lsb**2) / 3)
        out[name] = {
            "sndr_db": sndr,
            "enob": sndr_db_to_enob(sndr),
            "sigma_total_lsb": math.sqrt(total_sq),
            "share_lsb": share_lsb,
            "share_v": share_lsb * lsb_lo,
        }
    return out


def jitter_noise_lsb(sigma_t: float, fs: float) -> float:
    return 2 * math.pi * (fs / 2) * sigma_t * signal_rms_lsb()


def sndr_from_terms(terms_lsb: list[float]) -> float:
    total_sq = 1 / 12 + sum(t * t for t in terms_lsb)
    return 20 * math.log10(signal_rms_lsb() / math.sqrt(total_sq))


def ktc_floor(share_v: float) -> float:
    """Minimum per-side array capacitance (F) for differential kT/C noise <= share_v rms at 125 C."""
    return 2 * K_B * T_HOT / share_v**2


def mcs_nodes() -> list[tuple[int, int, int]]:
    """(parent, block, sign) per transition level, parents first: the MCS differential search tree.

    Level m is reached through signs s_1..s_m: e(T) = sum_i s_i * w_i * eps_i, w_i = 2^(9-i).
    The root (midscale, free first comparison) has parent -1.
    """
    nodes = [(-1, 0, 0)]
    frontier = [0]
    for i in range(N_BITS - 1):
        nxt = []
        for p in frontier:
            for s in (1, -1):
                nxt.append(len(nodes))
                nodes.append((p, i, s))
        frontier = nxt
    return nodes


def mcs_ideal_levels(nodes: list[tuple[int, int, int]]) -> list[int]:
    ideal = [0] * len(nodes)
    for k in range(1, len(nodes)):
        parent, block, sign = nodes[k]
        ideal[k] = ideal[parent] + sign * (1 << (N_BITS - 2 - block))
    return ideal


def mcs_level_order(nodes: list[tuple[int, int, int]]) -> list[int]:
    """Node indices sorted by ideal transition level, so index k is transition level k+1."""
    return sorted(range(len(nodes)), key=lambda k: mcs_ideal_levels(nodes)[k])


def threshold_errors(
    scheme: str,
    nodes: list[tuple[int, int, int]],
    sig: list[float],
    rng: random.Random,
    order: list[int],
) -> list[float]:
    """Transition-level errors (LSB) for one Monte Carlo draw of the block errors."""
    if scheme == "mcs":
        contrib = [
            w * rng.gauss(0.0, s)
            for w, s in zip((1 << (N_BITS - 2 - i) for i in range(N_BITS - 1)), sig)
        ]
        e = [0.0] * len(nodes)
        for k in range(1, len(nodes)):
            parent, block, sign = nodes[k]
            e[k] = e[parent] + sign * contrib[block]
        return [e[k] for k in order]
    # conventional differential: e_k = D(k) - (k/1024) * S, D(k) = sum_i b_i(k) 2^(10-i) eps_i
    step = [
        w * rng.gauss(0.0, s)
        for w, s in zip((1 << (N_BITS - 1 - i) for i in range(N_BITS)), sig)
    ]
    total = sum(step)
    d = [0.0] * CODES
    for k in range(1, CODES):
        low = k & -k
        d[k] = d[k ^ low] + step[N_BITS - 1 - low.bit_length() + 1]
    return [d[k] - (k / CODES) * total for k in range(1, CODES)]


def mc_linearity(
    scheme: str,
    nodes: list[tuple[int, int, int]],
    weights: list[int],
    sigma_u: float,
    samples: int,
    seed: int,
) -> dict:
    """Monte Carlo of transition-level errors for a linear CDAC error model.

    On each side, block i (weight w_i units) has relative error N(0, (sigma_u/sqrt(w_i))^2).
    The differential error, in differential LSB, is the average of the two independent
    sides, so eps_i ~ N(0, (sigma_u/sqrt(2 w_i))^2).
    Returns the per-threshold sigma of DNL/INL and the per-sample max statistics.
    """
    order = mcs_level_order(nodes)
    rng = random.Random(seed)
    sig = [sigma_u / math.sqrt(2 * w) for w in weights]
    dnl_s2 = [0.0] * (CODES - 2)
    inl_s2 = [0.0] * (CODES - 1)
    max_dnl, max_inl, min_dnl = [], [], []
    for _ in range(samples):
        e = threshold_errors(scheme, nodes, sig, rng, order)
        sum_e = sum(e)
        mean_e = sum_e / len(e)
        slope = (sum(t * x for t, x in zip(IDEAL_T, e)) - MEAN_T * sum_e) / SS_T
        # Actual LSB of the draw: slope of the fitted line, as analyze_ramp.
        lsb = 1.0 + slope
        worst_inl = 0.0
        for k, x in enumerate(e):
            v = (x - mean_e - slope * (IDEAL_T[k] - MEAN_T)) / lsb
            inl_s2[k] += v * v
            a = abs(v)
            worst_inl = max(worst_inl, a)
        worst_dnl = 0.0
        lo = 0.0
        for k in range(CODES - 2):
            d = (e[k + 1] - e[k] - slope) / lsb
            dnl_s2[k] += d * d
            a = abs(d)
            worst_dnl = max(worst_dnl, a)
            lo = min(lo, d)
        max_dnl.append(worst_dnl)
        min_dnl.append(lo)
        max_inl.append(worst_inl)
    stats = {}
    for name, data in (
        ("max_abs_dnl", max_dnl),
        ("max_abs_inl", max_inl),
        ("min_dnl", min_dnl),
    ):
        mu = statistics.fmean(data)
        sd = statistics.stdev(data)
        stats[name] = {
            "mean": mu,
            "sigma": sd,
            "mean_plus_3sigma": mu + 3 * sd,
            "p99_73": sorted(data)[math.ceil(MC_PERCENTILE * len(data)) - 1],
        }
    return {
        "per_threshold": {
            "dnl_sigma_max_lsb": math.sqrt(max(dnl_s2) / samples),
            "inl_sigma_max_lsb": math.sqrt(max(inl_s2) / samples),
        },
        "per_sample": stats,
    }


def switching_energy_cu_vref2(scheme: str) -> float:
    n = N_BITS
    if scheme == "conventional":
        return sum(2 ** (n + 1 - 2 * i) * (2**i - 1) for i in range(1, n + 1))
    if scheme == "monotonic":
        return sum(2 ** (n - 2 - i) for i in range(1, n))
    if scheme == "mcs":
        return 0.25 * sum(2 ** (n - 2 * i) * (2**i - 1) for i in range(1, n))
    raise ValueError(scheme)


def main() -> None:
    h("Scale")
    print(f"LSB (differential) = 2*VREF/2^N = {LSB * 1e3:.6f} mV at VREF = {VREF} V")
    print(
        f"LSB at VDD-10% = {2 * VDD_LO / CODES * 1e3:.6f} mV, at VDD+10% = {2 * VDD_HI / CODES * 1e3:.6f} mV (ratiometric)"
    )

    area_u = PLATE_SIDE_UM**2
    cu = cap_ff(PLATE_SIDE_UM)
    c_side = UNITS_PER_SIDE * cu * 1e-15

    h(
        f"Noise budget ({STIMULUS_DBFS:.0f} dBFS stimulus, VREF = {VDD_LO} V; kT/C actual, "
        "equal split: comparator, jitter, reference+distortion)"
    )
    nb = noise_budget(c_side)
    lsb_lo = nb["lsb_lo"]
    print(
        f"signal rms {signal_rms_lsb():.2f} LSB; LSB {lsb_lo * 1e3:.6f} mV; kT/C {nb['ktc_lsb']:.4f} LSB"
    )
    for name, fs in (("target", F_S), ("stretch", F_S_STRETCH)):
        r = nb[name]
        print(
            f"{name:8s} SNDR {r['sndr_db']:.2f} dB (ENOB {r['enob']:.2f} b): sigma_total {r['sigma_total_lsb']:.4f} LSB, "
            f"equal share {r['share_lsb']:.4f} LSB = {r['share_v'] * 1e3:.4f} mV rms"
        )
        comp = COMP_NOISE_V[name] / lsb_lo
        jit = jitter_noise_lsb(JITTER_S[name], fs)
        spur = signal_rms_lsb() / 10 ** (SFDR_DB[name] / 20)
        rest = math.sqrt(
            r["sigma_total_lsb"] ** 2 - nb["ktc_lsb"] ** 2 - comp**2 - jit**2
        )
        other = math.sqrt(rest**2 - spur**2)
        print(
            f"         stated comparator {COMP_NOISE_V[name] * 1e3:.2f} mV = {comp:.4f} LSB, jitter "
            f"{JITTER_S[name] * 1e12:.0f} ps at {fs / 1e6:.0f} MS/s = {jit:.4f} LSB -> reference+distortion "
            f"allowance {rest:.4f} LSB; one spur at {SFDR_DB[name]:.0f} dB = {spur:.4f} LSB, leaving "
            f"{other:.4f} LSB = {other * lsb_lo * 1e3:.4f} mV rms"
        )
    old = [
        nb["ktc_lsb"],
        0.67e-3 / lsb_lo,
        jitter_noise_lsb(25e-12, F_S),
        signal_rms_lsb() / 10 ** (66 / 20),
    ]
    print(
        f"superseded draft bounds (0.67 mV, 25 ps) plus one 66 dB spur: SNDR {sndr_from_terms(old):.2f} dB (< {SNDR_TARGET_DB})"
    )

    h("Unit capacitor (cap_cmim, square plate)")
    sigma_pdk = A_C_PDK_PERCENT_UM / math.sqrt(area_u)
    sigma_plan = A_C_PLAN_PERCENT_UM / math.sqrt(area_u)
    print(
        f"plate {PLATE_SIDE_UM} um x {PLATE_SIDE_UM} um = {area_u:.3f} um^2 -> C_u = {cu:.3f} fF"
    )
    print(
        f"sigma_u = A_C/sqrt(A_u): PDK constant {sigma_pdk:.3f} %, planning constant (2x derated) {sigma_plan:.3f} %"
    )
    print(
        f"array per side = {UNITS_PER_SIDE} units = {c_side * 1e12:.3f} pF; both sides {2 * c_side * 1e12:.3f} pF"
    )
    for label in ("target", "stretch"):
        c_min = ktc_floor(nb[label]["share_v"])
        print(
            f"kT/C floor ({label}, 125 C): C_side >= {c_min * 1e15:.3f} fF -> C_u >= {c_min / UNITS_PER_SIDE * 1e15:.4f} fF "
            f"(array is {c_side / c_min:.0f}x above the floor)"
        )
    sigma_ktc = ktc_noise_v(c_side)
    print(
        f"differential kT/C noise of the array at 125 C: {sigma_ktc * 1e3:.4f} mV rms = {sigma_ktc / lsb_lo:.4f} LSB at VREF = {VDD_LO} V"
    )

    h(
        f"Mismatch analysis (linear CDAC model, Monte Carlo, {MC_SAMPLES} samples, seed {MC_SEED})"
    )
    nodes = mcs_nodes()
    assert len(nodes) == CODES - 1
    mcs_weights = [1 << (N_BITS - 2 - i) for i in range(N_BITS - 1)]
    conv_weights = [1 << (N_BITS - 1 - i) for i in range(N_BITS)]
    print(
        f"closed form, MCS differential (two sides averaged): sigma(DNL)max = sqrt((2^9-1)/2)*sigma_u = {math.sqrt(511 / 2):.3f}*sigma_u; "
        f"sigma(e(T))max = sqrt(511/2)*sigma_u = {math.sqrt(511 / 2):.3f}*sigma_u"
    )
    print(
        f"closed form, conventional differential: sigma(DNL)max = sqrt((2^N-1)/2)*sigma_u = {math.sqrt((CODES - 1) / 2):.3f}*sigma_u "
        "(Saberi 2011 single array, averaged over two sides)"
    )
    results = {}
    for scheme, weights in (("mcs", mcs_weights), ("conventional", conv_weights)):
        for const_label, const in (
            ("PDK", A_C_PDK_PERCENT_UM),
            ("planning", A_C_PLAN_PERCENT_UM),
        ):
            su = const / math.sqrt(area_u) / 100
            r = mc_linearity(scheme, nodes, weights, su, MC_SAMPLES, MC_SEED)
            results[(scheme, const_label)] = r
            pt, ps = r["per_threshold"], r["per_sample"]
            print(
                f"{scheme:13s} C_u = {cu:.2f} fF, {const_label:8s} A_C = {const:.1f} %-um (sigma_u = {su * 100:.3f} %): "
                f"3*sigma(DNL) {3 * pt['dnl_sigma_max_lsb']:.3f} LSB, 3*sigma(INL) {3 * pt['inl_sigma_max_lsb']:.3f} LSB; "
                f"per-sample max|DNL| mu {ps['max_abs_dnl']['mean']:.3f} sigma {ps['max_abs_dnl']['sigma']:.3f} -> mu+3sigma "
                f"{ps['max_abs_dnl']['mean_plus_3sigma']:.3f} LSB; max|INL| mu {ps['max_abs_inl']['mean']:.3f} sigma "
                f"{ps['max_abs_inl']['sigma']:.3f} -> mu+3sigma {ps['max_abs_inl']['mean_plus_3sigma']:.3f} LSB; "
                f"99.73rd pct max|DNL| {ps['max_abs_dnl']['p99_73']:.3f} LSB"
            )

    h("Mismatch share of the linearity rows at the chosen C_u (MCS)")
    su = sigma_plan / 100
    ps = results[("mcs", "planning")]["per_sample"]
    f_dnl = ps["max_abs_dnl"]["p99_73"] / su
    f_inl = ps["max_abs_inl"]["p99_73"] / su
    print(
        f"99.73rd percentile: max|DNL| = {f_dnl:.2f} * sigma_u; max|INL| = {f_inl:.2f} * sigma_u (sigma_u as a fraction)"
    )
    systematic_dnl = DNL_TARGET - DNL_MISMATCH_SHARE
    for label, share, factor in (
        ("DNL", DNL_MISMATCH_SHARE, f_dnl),
        ("INL", INL_MISMATCH_SHARE, f_inl),
    ):
        sig_max = share / factor
        a_plan = (A_C_PLAN_PERCENT_UM / (100 * sig_max)) ** 2
        a_pdk = (A_C_PDK_PERCENT_UM / (100 * sig_max)) ** 2
        print(
            f"mismatch share of {label}: {share:.2f} LSB -> sigma_u <= {100 * sig_max:.3f} % -> A_u >= {a_plan:.2f} um^2 (planning), "
            f"{a_pdk:.2f} um^2 (PDK constant); square plate side >= {math.sqrt(a_plan):.2f} um / {math.sqrt(a_pdk):.2f} um"
        )
    for side in (2.0, 2.5, 3.0, 3.5):
        su_plan = A_C_PLAN_PERCENT_UM / 100 / side
        su_pdk = A_C_PDK_PERCENT_UM / 100 / side
        print(
            f"plate {side:.1f} um ({side * side:.2f} um^2, C_u = {cap_ff(side):.1f} fF, 512 units = {512 * cap_ff(side) / 1000:.2f} pF): "
            f"planning A_C 99.73rd pct max|DNL| {f_dnl * su_plan:.3f} LSB, max|INL| {f_inl * su_plan:.3f} LSB; "
            f"PDK A_C 99.73rd pct max|DNL| {f_dnl * su_pdk:.3f} LSB, max|INL| {f_inl * su_pdk:.3f} LSB"
        )
    stretch_share = 0.5 - systematic_dnl
    sig_stretch = 100 * stretch_share / f_dnl
    print(
        f"stretch |DNL| < 0.5 LSB with the same {systematic_dnl:.2f} LSB systematic share leaves {stretch_share:.2f} LSB for mismatch -> "
        f"sigma_u <= {sig_stretch:.3f} % -> A_u >= {(A_C_PLAN_PERCENT_UM / sig_stretch) ** 2:.2f} um^2 (planning), "
        f"{(A_C_PDK_PERCENT_UM / sig_stretch) ** 2:.2f} um^2 (PDK constant)"
    )

    h("Switching energy and power (differential closed forms in units of C_u*VREF^2)")
    e_cu = cu * 1e-15 * VREF**2
    for scheme in ("conventional", "monotonic", "mcs"):
        e = switching_energy_cu_vref2(scheme)
        print(
            f"{scheme:13s} {e:8.2f} C_u*VREF^2 = {e * e_cu * 1e15:.3f} fJ/conversion -> {e * e_cu * F_S * 1e6:.2f} uW at {F_S / 1e6:.0f} MS/s "
            f"({e * e_cu * F_S_STRETCH * 1e6:.2f} uW at {F_S_STRETCH / 1e6:.0f} MS/s)"
        )

    h("Walden FoM_W = P / (2^ENOB * f_s)")
    for label, p, enob, fs in (
        ("target typ", P_TARGET, ENOB_TARGET, F_S),
        ("target, ENOB 10", P_TARGET, 10.0, F_S),
        ("stretch", P_STRETCH, ENOB_TARGET, F_S),
    ):
        print(
            f"{label:17s} P = {p * 1e3:.2f} mW, ENOB {enob:.1f} b, f_s {fs / 1e6:.0f} MS/s -> FoM_W {p / (2**enob * fs) * 1e15:.1f} fJ/conv-step"
        )
    print(
        f"FoM_W {FOM_TARGET_FJ:.0f} fJ at ENOB {ENOB_TARGET} b, {F_S / 1e6:.0f} MS/s <-> P <= {FOM_TARGET_FJ * 1e-15 * 2**ENOB_TARGET * F_S * 1e3:.3f} mW"
    )
    print(
        f"FoM_W {FOM_TARGET_FJ:.0f} fJ at ENOB {N_BITS} b, {F_S / 1e6:.0f} MS/s <-> P <= {FOM_TARGET_FJ * 1e-15 * CODES * F_S * 1e3:.3f} mW"
    )
    print(
        f"Liu 2010 check: 0.826 mW, SNDR 57.0 dB (ENOB {sndr_db_to_enob(57.0):.2f} b), 50 MS/s -> {0.826e-3 / (2 ** sndr_db_to_enob(57.0) * 50e6) * 1e15:.1f} fJ/conv-step (published: 29)"
    )

    h(
        "Timing budget (synchronous, M = 16 clocks per conversion: 4 sample + 10 bit trials + 2 output/reset)"
    )
    c_block_max = (1 << (N_BITS - 2)) * cu * 1e-15
    path_ohm = SOURCE_OHM + SWITCH_AND_WIRE_OHM
    hot_array = hot_wcs_array_f(PLATE_SIDE_UM)
    track_load = hot_array + TRACK_PARASITIC_F
    print(
        f"ss, 125 C, 1.08 V, cap_wcs: {hot_array * 1e12:.3f} pF array + "
        f"{TRACK_PARASITIC_F * 1e12:.3f} pF parasitics per side; "
        f"{SOURCE_OHM:g} Ohm source + {SWITCH_AND_WIRE_OHM:g} Ohm switch and wiring budget"
    )
    for label, fs in (("target", F_S), ("stretch", F_S_STRETCH)):
        t_bit = 1 / (CLOCK_MULTIPLE * fs)
        t_acq = SAMPLE_CYCLES * t_bit
        tau_max = 0.5 * t_bit / HALF_LSB_TIME_CONSTANTS
        tau_acq = path_ohm * c_side
        max_load = max_acquisition_load_f(fs, path_ohm)
        print(
            f"{label:8s} f_clk {CLOCK_MULTIPLE * fs / 1e6:.0f} MHz, T_bit {t_bit * 1e9:.3f} ns, acquisition {t_acq * 1e9:.1f} ns"
        )
        print(
            f"         bit trial: settle to 0.5 LSB in half a cycle -> tau <= {tau_max * 1e9:.3f} ns -> R_eff <= {tau_max / c_block_max:.0f} Ohm "
            f"for the {c_block_max * 1e12:.2f} pF MSB block"
        )
        print(
            f"         nominal array alone: (R_source + R_on + R_wire) C_in = {tau_acq * 1e9:.2f} ns -> {HALF_LSB_TIME_CONSTANTS * tau_acq * 1e9:.1f} ns to 0.5 LSB "
            f"(needs <= {t_acq * 1e9:.1f} ns); one period at 12 x f_s is {1e9 / (12 * fs):.2f} ns"
        )
        print(
            f"         acquisition limit: RC <= {path_ohm * max_load * 1e9:.3f} ns; "
            f"at {path_ohm:.0f} Ohm, C_in <= {max_load * 1e12:.3f} pF per side "
            f"(C_u <= {max_load / UNITS_PER_SIDE * 1e15:.2f} fF with zero parasitics)"
        )
        print(
            f"         hot cap_wcs: settle in {HALF_LSB_TIME_CONSTANTS * path_ohm * track_load * 1e9:.3f} ns; "
            f"residual {CODES * math.exp(-t_acq / (path_ohm * track_load)):.3f} LSB; "
            f"parasitic margin after array {(max_load - hot_array) * 1e12:.3f} pF at budgeted R; "
            f"R_on + R_wire ceiling {path_ohm * max_load / track_load - SOURCE_OHM:.2f} Ohm at budgeted C"
        )
        print(
            f"         logic allowance = T_bit - settle - comparator: {t_bit * 1e9 - 0.5 * t_bit * 1e9 - COMP_DECISION_BOUND_NS:.3f} ns "
            f"(comparator design-target bound {COMP_DECISION_BOUND_NS} ns; sibling at 0.1 mV: 1.662 ns nominal CM, 1.705 ns size sweep; "
            f"{COMP_DECISION_NS_50MV} ns at 50 mV)"
        )

    h(
        f"External clock sampling-edge time error (equal-share bound at f_in = f_s/2, {STIMULUS_DBFS:.0f} dBFS, VREF = {VDD_LO} V)"
    )
    for label, fs in (("target", F_S), ("stretch", F_S_STRETCH)):
        t_j = nb[label]["share_lsb"] / jitter_noise_lsb(1.0, fs)
        print(
            f"{label:8s} equal share allows sigma_jitter <= {t_j * 1e12:.2f} ps rms; design target {JITTER_S[label] * 1e12:.0f} ps"
        )

    h("Area estimate (planning only; not a spec value)")
    pitch = PLATE_SIDE_UM + 1.6
    array_um2 = 1.3 * 2 * UNITS_PER_SIDE * pitch**2
    fixed_um2 = 12000.0
    core_um2 = array_um2 + fixed_um2
    print(
        f"unit pitch {pitch:.1f} um, CDAC incl. dummies ~{array_um2:.0f} um^2, comparator+switches+digital+PDN ~{fixed_um2:.0f} um^2"
    )
    print(
        f"core ~{core_um2 * 1e-6:.4f} mm^2; with guard ring and 30 % halo ~{core_um2 * 1.3 * 1e-6:.4f} mm^2 "
        f"(target <= {AREA_TARGET_MM2} mm^2, stretch <= {AREA_STRETCH_MM2} mm^2)"
    )
    print(
        f"PDN preset sg13g2 minimum core span: 13.6 + 2*2.2 + 4.0 = {13.6 + 2 * 2.2 + 4.0:.1f} um"
    )


if __name__ == "__main__":
    main()
