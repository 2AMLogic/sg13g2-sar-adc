#!/usr/bin/env python3
"""Measure the cap_cmim mismatch constant that IHP-Open-PDK's model actually gives.

capacitors_mod_mismatch.lib scales every cap_cmim instance by
1 + (agauss(1, 0.01, sigma) - 1) / sqrt(l*w*1e12), which reads as a Pelgrom-style
sigma(dC/C) = A_C / sqrt(A[um^2]) with A_C = 1.0 %-um. The target spec's linearity
budget rests on that reading, so this probe checks it against the simulator: many
same-size instances in one deck, one AC analysis, the current through each driving
source gives its capacitance. One short local ngspice run; no grid.

    python3 spec/dr-0001-support/cmim_mismatch_probe.py <PDK_ROOT>/ihp-sg13g2

Prints, per plate size: nominal C, mean C, sample sigma(dC/C), the model's predicted
sigma, and the same statistics with mismatch disabled (mm_ok=0), which must be 0.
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
    caps: dict[float, list[float]] = {s: [] for s in sides}
    # batch-mode .print output: one block per .print line; its header names the
    # source, the data line that follows carries "0 <freq> <real>, <imag>"
    tag = ""
    for line in (proc.stdout + proc.stderr).splitlines():
        m = re.search(r"\bv([a-z]\d+)#branch", line)
        if m:
            tag = m.group(1)
            continue
        parts = line.replace(",", " ").split()
        if tag and len(parts) == 4 and parts[0] == "0":
            caps[sides["abcdefghij".index(tag[0])]].append(
                math.hypot(float(parts[2]), float(parts[3]))
                / (2 * math.pi * 1e6)
                * 1e15
            )
            tag = ""
    return caps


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
    mm = run(pdk, SIDES_UM, 1)
    nom = run(pdk, SIDES_UM, 0)
    for side in SIDES_UM:
        a, b = mm[side], nom[side]
        if not a or not b:
            sys.exit("probe failed: no capacitance parsed from the ngspice output")
        c_nom = (
            CAP_AREA_DENSITY_FF_PER_UM2 * side**2 + 4 * CAP_PERIMETER_FF_PER_UM * side
        )
        mean_a = statistics.fmean(a)
        print(
            f"plate {side} x {side} um: nominal C = {c_nom:.3f} fF; measured mean = {mean_a:.4f} fF (n = {len(a)}); "
            f"sigma(dC/C) = {statistics.stdev(a) / mean_a * 100:.4f} %; predicted A_C/sqrt(A) = "
            f"{A_C_PERCENT_UM / side:.4f} %; mm_ok=0 spread = {statistics.pstdev(b) / statistics.fmean(b) * 100:.2e} %"
        )


if __name__ == "__main__":
    main()
