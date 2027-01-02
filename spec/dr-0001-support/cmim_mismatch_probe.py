#!/usr/bin/env python3
"""Measure the cap_cmim mismatch constant that IHP-Open-PDK's model actually gives.

capacitors_mod_mismatch.lib scales every cap_cmim instance by
1 + (agauss(1, 0.01, sigma) - 1) / sqrt(l*w*1e12), which reads as a Pelgrom-style
sigma(dC/C) = A_C / sqrt(A[um^2]) with A_C = 1.0 %-um. The target spec's linearity
budget rests on that reading, so this probe checks it against the simulator: many
same-size instances in one deck, one AC analysis, the current through each driving
source gives its capacitance. One short local ngspice run per setting; no grid.

    python3 spec/dr-0001-support/cmim_mismatch_probe.py <PDK_ROOT>/ihp-sg13g2

Prints, per plate size: nominal C, mean C, sample sigma(dC/C), the model's predicted
sigma, and the spread with mismatch disabled (mm_ok=0), which must be 0. The
enabled sample sigma must lie within five approximate standard errors of the
predicted sigma for each size. Exits non-zero if ngspice fails, any instance
lacks a valid reading, or either mismatch check fails.
"""

from __future__ import annotations

import math
import os
import re
import statistics
import subprocess
import sys
import tempfile

SIDES_UM = (3.0, 7.0)
INSTANCES = 1000
SEED = 20261215
A_C_PERCENT_UM = 1.0
CAP_AREA_DENSITY_FF_PER_UM2 = 1.5  # cornerCAP.lib cap_typ: cap_carea
CAP_PERIMETER_FF_PER_UM = 0.04  # cmim_core CJSW = 40 aF/um
CONTROL_TOLERANCE = 1e-9  # relative spread allowed in the mm_ok=0 control


def parse(output: str, sides: tuple[float, ...]) -> dict[float, list[float]]:
    """One capacitance (fF) per instance from the batch output, or ValueError.

    Batch-mode ``.print`` writes one block per line: its header names the source,
    the data line that follows carries ``0 <freq> <real>, <imag>``.
    """
    readings: dict[str, float] = {}
    tag = ""
    for line in output.splitlines():
        m = re.search(r"\bv([a-z]\d+)#branch", line)
        if m:
            tag = m.group(1)
            continue
        parts = line.replace(",", " ").split()
        if tag and len(parts) == 4 and parts[0] == "0":
            cap = (
                math.hypot(float(parts[2]), float(parts[3]))
                / (2 * math.pi * 1e6)
                * 1e15
            )
            if not (math.isfinite(cap) and cap > 0):
                raise ValueError(f"instance {tag}: unusable capacitance {cap!r}")
            readings[tag] = cap
            tag = ""
    caps: dict[float, list[float]] = {}
    for n, side in enumerate(sides):
        tags = [f"{chr(ord('a') + n)}{k}" for k in range(INSTANCES)]
        absent = sum(t not in readings for t in tags)
        if absent:
            raise ValueError(
                f"{side} um: {absent} of {INSTANCES} instances have no reading"
            )
        caps[side] = [readings[t] for t in tags]
    return caps


def check_control(caps: dict[float, list[float]]) -> None:
    """With mismatch disabled, identical plates must read identically."""
    for side, values in caps.items():
        spread = (max(values) - min(values)) / statistics.fmean(values)
        if spread > CONTROL_TOLERANCE:
            raise ValueError(
                f"{side} um: mm_ok=0 control has relative spread {spread:.2e}, not zero"
            )


def check_mismatch(side: float, values: list[float]) -> float:
    """Check and return the enabled sample sigma(dC/C) in percent."""
    measured = statistics.stdev(values) / statistics.fmean(values) * 100
    predicted = A_C_PERCENT_UM / side
    # For N independent Gaussian draws the sample standard deviation has
    # approximate relative standard error 1/sqrt(2*(N-1)). Five standard
    # errors allow ~11.2% relative deviation at N=1000.
    tolerance = 5 / math.sqrt(2 * (len(values) - 1))
    if not abs(measured - predicted) <= predicted * tolerance:
        raise ValueError(
            f"{side} um: mm_ok=1 sigma(dC/C) = {measured:.4f} %, "
            f"expected {predicted:.4f} % within {tolerance:.1%} relative tolerance"
        )
    return measured


def run(pdk: str, sides: tuple[float, ...], mm_ok: int) -> dict[float, list[float]]:
    models = os.path.join(pdk, "libs.tech", "ngspice", "models")
    with tempfile.NamedTemporaryFile("w", suffix=".spice", delete=False) as deck:
        deck.write(f"* cap_cmim mismatch probe (mm_ok={mm_ok})\n")
        deck.write(f".option seed={SEED} numdgt=10\n")
        deck.write(f".lib {os.path.join(models, 'cornerCAP.lib')} cap_typ_mismatch\n")
        for n, side in enumerate(sides):
            for k in range(INSTANCES):
                tag = f"{chr(ord('a') + n)}{k}"
                deck.write(
                    f"X{tag} p{tag} 0 cap_cmim l={side}u w={side}u mm_ok={mm_ok}\n"
                )
                deck.write(f"V{tag} p{tag} 0 dc 0 ac 1\n")
        deck.write(".ac lin 1 1meg 1meg\n")
        for n in range(len(sides)):
            for k in range(INSTANCES):
                deck.write(f".print ac i(v{chr(ord('a') + n)}{k})\n")
        deck.write(".end\n")
        path = deck.name
    try:
        proc = subprocess.run(
            ["ngspice", "-b", path],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
    finally:
        os.unlink(path)
    if proc.returncode != 0:
        raise ValueError(
            f"ngspice exited {proc.returncode} (mm_ok={mm_ok}): {proc.stderr.strip()[-500:]}"
        )
    return parse(proc.stdout + proc.stderr, sides)


def main() -> None:
    pdk = (
        sys.argv[1]
        if len(sys.argv) > 1
        else os.environ.get("IHP_SG13G2_ROOT")
        or os.path.join(os.environ.get("PDK_ROOT", ""), "ihp-sg13g2")
    )
    if not os.path.isfile(
        os.path.join(pdk, "libs.tech", "ngspice", "models", "cornerCAP.lib")
    ):
        sys.exit(
            "usage: cmim_mismatch_probe.py <PDK_ROOT>/ihp-sg13g2   (or set IHP_SG13G2_ROOT or PDK_ROOT)"
        )
    print(f"PDK: {pdk}; instances per size: {INSTANCES}; seed: {SEED}")
    try:
        mm = run(pdk, SIDES_UM, 1)
        nom = run(pdk, SIDES_UM, 0)
        check_control(nom)
        spreads = {side: check_mismatch(side, values) for side, values in mm.items()}
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"probe failed: {exc}")
    for side in SIDES_UM:
        a, b = mm[side], nom[side]
        c_nom = (
            CAP_AREA_DENSITY_FF_PER_UM2 * side**2 + 4 * CAP_PERIMETER_FF_PER_UM * side
        )
        mean_a = statistics.fmean(a)
        print(
            f"plate {side} x {side} um: nominal C = {c_nom:.3f} fF; measured mean = {mean_a:.4f} fF (n = {len(a)}); "
            f"sigma(dC/C) = {spreads[side]:.4f} %; predicted A_C/sqrt(A) = "
            f"{A_C_PERCENT_UM / side:.4f} %; mm_ok=0 spread = {statistics.pstdev(b) / statistics.fmean(b) * 100:.2e} %"
        )


if __name__ == "__main__":
    main()
