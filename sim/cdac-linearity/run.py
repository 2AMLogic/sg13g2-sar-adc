#!/usr/bin/env python3
"""Run the CDAC linearity cases through ``klt sim`` and write one record.

    python3 sim/cdac-linearity/run.py prepare   # netlists and requests in _build/
    python3 sim/cdac-linearity/run.py local     # the three single-die cases
    python3 sim/cdac-linearity/run.py batch     # population and control, on the fleet
    python3 sim/cdac-linearity/run.py record <record-id>

``batch`` never runs locally. Reports land in ``_build/reports/``; ``record``
reduces them and writes ``records/<record-id>/`` (it refuses to overwrite).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import random
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cdac  # noqa: E402
import gen_cdac  # noqa: E402

BUILD = HERE / "_build"
REPORTS = BUILD / "reports"
RECORDS = HERE / "records"

UNIT_F = gen_cdac.unit_capacitance_f(cdac.UNIT_SIDE_UM, cdac.UNIT_SIDE_UM)
SIDE_F = cdac.UNITS * UNIT_F
#: Stated top-plate parasitic: 5 % of the nominal side capacitance. An
#: assumption for this exploration, not an extracted value.
C_PAR_FRACTION = 0.05
C_PAR_F = C_PAR_FRACTION * SIDE_F
PLANTED_UNITS = 0.5

MC = {"n": 2000, "seed": 41, "vary": "mismatch"}
#: case -> (bench arguments, cornerCAP.lib section, monte_carlo)
LOCAL = {
    "ideal": ({}, "cap_typ", None),
    "planted": ({"planted_units": PLANTED_UNITS}, "cap_typ", None),
    "parasitic": ({"c_par_f": C_PAR_F}, "cap_typ", None),
}
BATCH = {
    "mismatch": ({"c_par_f": C_PAR_F}, "cap_typ_mismatch", MC),
    "control": ({"c_par_f": C_PAR_F}, "cap_typ", MC),
}
BOOTSTRAP = 2000
#: Printed by spec/dr-0001-support/calc.py of PR #5 (head d6e0f09) for this
#: array at the PDK matching constant: a behavioural model, not silicon.
#: Its max statistics are against a best-fit line.
PR5_REFERENCE = {"three_sigma_dnl_lsb": 0.160, "p99_73_dnl_abs_max": 0.162,
                 "p99_73_inl_abs_max": 0.182}


def prepare() -> None:
    for case, (bench, section, mc) in {**LOCAL, **BATCH}.items():
        d = BUILD / case
        d.mkdir(parents=True, exist_ok=True)
        (d / cdac.INCLUDE_NAME).write_text(gen_cdac.array_netlist())
        (d / "bench.spice").write_text(cdac.bench_netlist(**bench))
        body = cdac.request("bench.spice", section, mc)
        if mc:
            body["batch"] = {"job_timeout_s": 3600}
            body["options"]["timeout_s"] = 120
        (d / "request.json").write_text(json.dumps(body, indent=1) + "\n")


def simulate(case: str, extra: list[str]) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"{case}.json"
    cmd = ["klt", "sim", str(BUILD / case / "request.json"), "-o", str(BUILD / case / "out"),
           "--report-out", str(out), "--format", "json", *extra]
    code = subprocess.run(cmd, stdout=subprocess.DEVNULL, check=False).returncode
    if code != 0:
        raise SystemExit(f"{case}: klt sim exited {code}; see {out}")


def load(case: str) -> tuple[dict, list[dict]]:
    """The report and, per corner entry, its raw measured values."""
    report = json.loads((REPORTS / f"{case}.json").read_text())
    rows = []
    for corner in report["corners"]:
        if corner["status"] != "pass":
            raise SystemExit(f"{case}: {corner['corner_id']} is {corner['status']}")
        rows.append({m["name"]: m["value"] for m in corner["measurements"]})
    return report, rows


def order_ci(data: list[float], q: float, level: float = 0.95) -> dict:
    """The q-quantile with a distribution-free (binomial order statistic) CI.
    A bound that no order statistic can give is None."""
    n, ordered = len(data), sorted(data)
    cdf, total = [], 0.0
    for i in range(n + 1):
        total += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                          + i * math.log(q) + (n - i) * math.log1p(-q))
        cdf.append(total)
    tail = (1 - level) / 2
    # X_(r) <= quantile with probability 1 - cdf[r-1] (r is 1-based).
    low = max((r for r in range(1, n + 1) if cdf[r - 1] <= tail), default=None)
    high = min((r for r in range(1, n + 1) if cdf[r - 1] >= 1 - tail), default=None)
    return {"value": ordered[math.ceil(q * n) - 1],
            "ci95": [None if r is None else ordered[r - 1] for r in (low, high)]}


def spread(data: list[float]) -> dict:
    """Mean and sample standard deviation with bootstrap 95 % CIs, and quantiles."""
    rng = random.Random(MC["seed"])
    means, sds = [], []
    for _ in range(BOOTSTRAP):
        draw = rng.choices(data, k=len(data))
        means.append(statistics.fmean(draw))
        sds.append(statistics.stdev(draw))

    def ci(values):
        ordered = sorted(values)
        return [ordered[int(0.025 * BOOTSTRAP)], ordered[int(0.975 * BOOTSTRAP) - 1]]

    return {"n": len(data), "mean": statistics.fmean(data), "mean_ci95": ci(means),
            "stdev": statistics.stdev(data), "stdev_ci95": ci(sds), "max": max(data),
            "p50": order_ci(data, 0.5), "p95": order_ci(data, 0.95), "p99_73": order_ci(data, 0.9973)}


def sd_ci(value: float, n: int) -> list[float]:
    """Normal-theory 95 % CI of a sample standard deviation."""
    half = 1.96 / math.sqrt(2 * (n - 1))
    return [value * (1 - half), value * (1 + half)]


def summarise_die(values: dict) -> dict:
    e = cdac.evaluate(values)
    return {
        **{line: {key: e[line][key] for key in ("dnl_abs_max", "inl_abs_max", "missing_code_count")}
           for line in ("best_fit", "endpoint")},
        "gain": e["gain"], "attenuation": e["attenuation"],
        "composition_residual_lsb": cdac.check_residual_lsb(values),
    }


def population(rows: list[dict]) -> dict:
    die_deltas = [cdac.deltas(row) for row in rows]
    dies = [cdac.evaluate(values) for values in die_deltas]
    n = len(dies)
    out: dict = {"n": n}
    for line in ("best_fit", "endpoint"):
        for key in ("dnl_abs_max", "inl_abs_max"):
            out[f"{line}.{key}"] = spread([d[line][key] for d in dies])
        out[f"{line}.dies_with_missing_codes"] = sum(d[line]["missing_code_count"] > 0 for d in dies)
    out["gain"] = spread([d["gain"] for d in dies])
    out["composition_residual_lsb_max"] = max(cdac.check_residual_lsb(values) for values in die_deltas)

    hand = dict(zip(("dnl_lsb", "inl_lsb"), cdac.hand_sigma()))
    for key, sigmas in hand.items():
        code = max((c for c, s in enumerate(sigmas) if s is not None), key=lambda c: sigmas[c])
        sample = statistics.stdev(d["endpoint"][key][code] for d in dies)
        out[f"per_code.{key}"] = {
            "code": code, "hand_sigma": sigmas[code], "mc_sigma": sample,
            "mc_sigma_ci95": sd_ci(sample, n), "ratio": sample / sigmas[code],
        }

    groups = {}
    sizes = gen_cdac.group_sizes(cdac.WEIGHTS, cdac.UNITS)
    for side in gen_cdac.SIDES:
        caps = [cdac.group_capacitances_f(values, side, C_PAR_F) for values in die_deltas]
        for i, (name, w) in enumerate(zip(gen_cdac.group_names(cdac.WEIGHTS), sizes)):
            column = [c[i] for c in caps]
            rel = statistics.stdev(column) / statistics.fmean(column)
            expected = cdac.SIGMA_UNIT / math.sqrt(w)
            groups[f"{side}_{name}"] = {
                "weight": w, "relative_sigma": rel, "ci95": sd_ci(rel, n),
                "sigma_u_over_sqrt_w": expected, "ratio": rel / expected,
                "mean_over_nominal": statistics.fmean(column) / (w * UNIT_F),
            }
    out["groups"] = groups
    return out


def control(rows: list[dict]) -> dict:
    """Largest peak-to-peak of any raw measurement across the population."""
    worst = max(max(r[name] for r in rows) - min(r[name] for r in rows) for name in rows[0])
    dies = [summarise_die(cdac.deltas(rows[0]))]
    return {"n": len(rows), "max_peak_to_peak_v": worst, "die": dies[0]}


def samples_csv(rows: list[dict], report: dict) -> bytes:
    text = io.StringIO()
    names = list(rows[0])
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(["sample_index", "rndseed_corner_id", *names])
    for i, (row, corner) in enumerate(zip(rows, report["corners"])):
        writer.writerow([i, corner["corner_id"], *(repr(row[n]) for n in names)])
    return gzip.compress(text.getvalue().encode(), mtime=0)


def record(record_id: str) -> Path:
    target = RECORDS / record_id
    if target.exists():
        raise SystemExit(f"{target} exists; records are append-only, use a new id")
    loaded = {case: load(case) for case in (*LOCAL, *BATCH)}
    summary: dict = {
        "exploratory": True,
        "unit_f": UNIT_F, "side_f": SIDE_F, "c_par_f": C_PAR_F, "sigma_unit": cdac.SIGMA_UNIT,
        "planted_units": PLANTED_UNITS, "monte_carlo": MC,
    }
    for case in LOCAL:
        report, rows = loaded[case]
        summary[case] = summarise_die(cdac.deltas(rows[0]))
    planted = cdac.evaluate(cdac.deltas(loaded["planted"][1][0]))["endpoint"]["dnl_lsb"]
    d = PLANTED_UNITS
    summary["planted"]["dnl_mid_codes"] = {
        "hand": 510 * d / (511 + d), "simulated": [planted[511], planted[512]]}
    summary["planted"]["dnl_other_codes"] = {
        "hand": -d / (511 + d),
        "simulated_min_max": [f(v for c, v in enumerate(planted) if v is not None and c not in (511, 512))
                              for f in (min, max)]}
    summary["parasitic"]["hand_attenuation"] = 1 / (1 + C_PAR_FRACTION)
    summary["parasitic"]["gain_change_vs_ideal"] = summary["parasitic"]["gain"] - summary["ideal"]["gain"]
    summary["mismatch"] = population(loaded["mismatch"][1])
    summary["pr5_reference"] = PR5_REFERENCE
    summary["control"] = control(loaded["control"][1])
    summary["provenance"] = {
        case: {
            "engine_version": report["environment"].get("engine_version"),
            # corner_ids repeat the second column of the samples CSV.
            "remote": {k: v for k, v in (report["environment"].get("remote") or {}).items()
                       if k != "corner_ids"} or None,
            "section": {**LOCAL, **BATCH}[case][1],
            "sha256": {p: hashlib.sha256((BUILD / case / p).read_bytes()).hexdigest()
                       for p in (cdac.INCLUDE_NAME, "bench.spice", "request.json")},
        }
        for case, (report, _) in loaded.items()
    }
    target.mkdir(parents=True)
    (target / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    for case, (report, rows) in loaded.items():
        (target / f"{case}.samples.csv.gz").write_bytes(samples_csv(rows, report))
        (target / f"{case}.request.json").write_bytes((BUILD / case / "request.json").read_bytes())
    return target


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=("prepare", "local", "batch", "record"))
    ap.add_argument("record_id", nargs="?")
    ap.add_argument("--wait-for-capacity", type=int, default=600, metavar="SECONDS")
    args = ap.parse_args(argv)
    if args.step == "prepare":
        prepare()
    elif args.step == "local":
        prepare()
        for case in LOCAL:
            simulate(case, ["--backend", "local"])
    elif args.step == "batch":
        prepare()
        for case in BATCH:
            simulate(case, ["--backend", "batch", "--wait-for-capacity", str(args.wait_for_capacity)])
    else:
        if not args.record_id:
            ap.error("record needs a <record-id>")
        print(record(args.record_id))
    return 0


if __name__ == "__main__":
    sys.exit(main())
