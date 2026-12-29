"""Seeded Monte Carlo draws at one PVT point, with their bookkeeping.

GENERIC CORE. One draw is one ``ngspice`` run of the testbench at one
:class:`corners.PvtPoint` with an explicit seed. The draws share a
``corner_id``, so each gets its own directory, ``draws/seed-<n>/``, holding
its deck and log.

The seed is applied by putting ``setseed <n>`` and ``reset`` ahead of the
testbench's analyses. Both are needed: the model expressions are evaluated
when the circuit loads, so without ``reset`` the seed does not reach them.
ngspice ignores a seed below 1 with only a warning and still returns a
measurement, so such a range is refused up front (:func:`seed_list`) and a
log carrying that warning fails its draw.

A draw that fails stays in the draw count and is listed; it is never dropped.
Statistics use the successful draws only and say which seeds those are, and a
population with any failed draw is not ``complete``. The standard deviation is
the sample standard deviation (n - 1 divisor).

The manifest's ``checks`` are not evaluated here: a population is reported,
not graded.

Seeding and statistics need neither ngspice nor a PDK.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .corners import MISMATCH_SUFFIX, Corner, PvtPoint
from .runner import PointResult, run_point
from .testbench import Testbench

#: ngspice reads the seed into a C ``int``.
MAX_SEED = 2**31 - 1

DRAWS_DIRNAME = "draws"
SUMMARY_NAME = "summary.json"
STDEV_KIND = "sample (n - 1 divisor)"

_SEED_IGNORED_RE = re.compile(r"Cannot use \S+ as seed|Command 'setseed[^']*' ignored")
_OWN_SEED_RE = re.compile(r"\b(?:setseed|rndseed|seed)\b", re.IGNORECASE)


def seed_list(first_seed: int, draws: int) -> list[int]:
    """The seeds ``first_seed .. first_seed + draws - 1``, or ValueError."""
    if draws < 1:
        raise ValueError(f"the draw count must be >= 1 (got {draws})")
    if first_seed < 1:
        raise ValueError(
            f"every seed must be >= 1 (first seed is {first_seed}); ngspice ignores "
            "a seed below 1 and still returns a result"
        )
    if first_seed + draws - 1 > MAX_SEED:
        raise ValueError(f"every seed must be <= {MAX_SEED}")
    return list(range(first_seed, first_seed + draws))


def check_corner(corner: Corner, negative_control: bool) -> None:
    """A population needs mismatch in every family; its control needs none."""
    if negative_control:
        if any(section.endswith(MISMATCH_SUFFIX) for section in corner.sections):
            raise ValueError(
                f"corner {corner.name!r} loads mismatch sections; the negative control "
                "needs a corner without them (e.g. tt)"
            )
    elif not corner.mismatch:
        raise ValueError(
            f"corner {corner.name!r} has no mismatch sections ({', '.join(corner.sections)}); "
            f"use a *{MISMATCH_SUFFIX} corner, or mark the run with --negative-control"
        )


def check_seed_ownership(tb: Testbench) -> None:
    """Refuse a testbench that sets a seed itself and could override the draw's."""
    option_cards = [
        line.strip() for line in tb.captured_netlist().decode("utf-8").splitlines()
        if line.strip().lower().startswith(".opt")
    ]
    for text in [*tb.analyses, *tb.options, *option_cards]:
        if _OWN_SEED_RE.search(text):
            raise ValueError(
                f"{tb.name}: {text!r} sets a simulator seed; the Monte Carlo runner "
                "owns the seed of every draw"
            )


def seeded(tb: Testbench, seed: int) -> Testbench:
    return dataclasses.replace(tb, analyses=(f"setseed {seed}", "reset", *tb.analyses))


def draw_dir(root: Path, seed: int) -> Path:
    return root / DRAWS_DIRNAME / f"seed-{seed}"


def run_draws(
    tb: Testbench,
    pdk,
    point: PvtPoint,
    seeds: list[int],
    workdir: Path,
    log_dir: Path | None = None,
    jobs: int = 1,
) -> list[tuple[int, PointResult]]:
    """One :func:`runner.run_point` per seed, returned in seed order."""

    def _one(seed: int) -> tuple[int, PointResult]:
        result = run_point(
            seeded(tb, seed), pdk, point, draw_dir(workdir, seed),
            log_dir=None if log_dir is None else draw_dir(log_dir, seed),
        )
        if result.log_path is not None and _SEED_IGNORED_RE.search(
                result.log_path.read_text(errors="replace")):
            result.status = "failed"
            result.message = f"ngspice ignored setseed {seed}"
        return seed, result

    with ThreadPoolExecutor(max_workers=max(jobs, 1)) as pool:
        return list(pool.map(_one, seeds))


def measure_stats(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "mean": None, "stdev": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean": statistics.fmean(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else None,
        "min": min(values),
        "max": max(values),
    }


def control_problems(stats: dict[str, dict]) -> list[str]:
    """Why a negative control did not show zero spread (empty == it did)."""
    problems = []
    for name, s in stats.items():
        if s["n"] < 2:
            problems.append(f"{name}: {s['n']} successful draw(s); zero spread needs at least 2")
        elif s["min"] != s["max"]:
            problems.append(f"{name}: spread across seeds (min {s['min']!r}, max {s['max']!r})")
    return problems


def summarize_draws(
    tb: Testbench,
    point: PvtPoint,
    seeds: list[int],
    results: list[tuple[int, PointResult]],
    negative_control: bool = False,
    base: Path | None = None,
) -> dict:
    """The population summary. ``results`` are checked against ``seeds``, so a
    seed with no result is a listed failure, not a smaller population."""
    by_seed = dict(results)
    draws, failures = [], []
    for seed in seeds:
        result = by_seed.get(seed)
        if result is None:
            failures.append({"seed": seed, "status": "error", "message": "no result"})
            draws.append({"seed": seed, "status": "error", "measurements": {}})
            continue
        entry = result.as_dict(base=base)
        draws.append({
            "seed": seed,
            "status": result.status,
            "measurements": {
                n: v if math.isfinite(v) else None for n, v in result.measurements.items()
            },
            "deck": entry["deck"],
            "log": entry["log"],
        })
        if result.status != "ok":
            failures.append({"seed": seed, "status": result.status, "message": result.message})
    ok = [d for d in draws if d["status"] == "ok"]
    stats = {name: measure_stats([d["measurements"][name] for d in ok]) for name in tb.measure}
    control = control_problems(stats) if negative_control else []
    complete = not failures
    return {
        "kind": "monte-carlo",
        "status": "error" if not complete else "fail" if control else "complete",
        "complete": complete,
        "negative_control": negative_control,
        "control_problems": control,
        "point": point.as_dict(),
        "first_seed": seeds[0],
        "draw_count": len(seeds),
        "seeds": list(seeds),
        "successful_draws": len(ok),
        "statistics_seeds": [d["seed"] for d in ok],
        "stdev_kind": STDEV_KIND,
        "statistics": stats,
        "failures": failures,
        "draws": draws,
    }


def _num(value) -> str:
    return "n/a" if value is None else f"{value:.10g}"


def render_report(summary: dict) -> str:
    """The summary as text: the terminal report and the body of a record."""
    point = summary["point"]
    lines = [
        f"- **Status**: {summary['status']}"
        + ("" if summary["complete"] else " (INCOMPLETE: not every draw succeeded)"),
        "- **Run type**: " + ("NEGATIVE CONTROL (no mismatch; expects zero spread)"
                              if summary["negative_control"] else "mismatch Monte Carlo"),
        f"- **PVT point**: {point['corner']}, {point['temp_c']:g} C, {point['vdd']:g} V",
        f"- **Corner sections**: {', '.join(point['corner_sections'])}",
        f"- **Draw count**: {summary['draw_count']} "
        f"({summary['successful_draws']} successful, {len(summary['failures'])} failed)",
        f"- **Seeds**: {', '.join(map(str, summary['seeds']))}",
        "- **Statistics use**: successful draws only, seeds "
        + (", ".join(map(str, summary["statistics_seeds"])) or "none"),
        f"- **Standard deviation**: {summary['stdev_kind']}",
        "- **Manifest checks**: not evaluated",
        "",
        "| Measure | n | Mean | Std dev | Min | Max |",
        "|---|---|---|---|---|---|",
    ]
    for name, s in summary["statistics"].items():
        lines.append(f"| {name} | {s['n']} | {_num(s['mean'])} | {_num(s['stdev'])} "
                     f"| {_num(s['min'])} | {_num(s['max'])} |")
    lines += ["", "Failures:" if summary["failures"] else "Failures: none"]
    lines += [f"- seed {f['seed']}: {f['status']}: {f['message']}" for f in summary["failures"]]
    if summary["control_problems"]:
        lines += ["", "Negative control FAILED:"]
        lines += [f"- {problem}" for problem in summary["control_problems"]]
    return "\n".join(lines) + "\n"


def render_record(record: dict) -> str:
    """Markdown evidence record for a recorded population."""
    tb = record["testbench"]
    names = list(record["statistics"])
    lines = [
        f"# Monte Carlo record {record['record_id']}",
        "",
        f"- **Experiment**: {tb['experiment']}",
        f"- **Claim**: {record['claim'] or 'none stated'}",
        f"- **Supersedes**: {record['supersedes'] or 'nothing'}",
        f"- **Started (UTC)**: {record['started_utc']}",
        f"- **Netlist**: {tb['netlist']} ({tb['netlist_provenance']}), "
        f"sha256 {tb['netlist_sha256']}",
        f"- **Manifest sha256**: {tb['manifest_sha256']}",
        f"- **Evidence bundle**: {record['evidence_dir']}",
        render_report(record).rstrip("\n"),
        "",
        "## Draws",
        "",
        "| Seed | Status | " + " | ".join(names) + " |",
        "|" + "---|" * (len(names) + 2),
    ]
    for draw in record["draws"]:
        values = " | ".join(_num(draw["measurements"].get(n)) for n in names)
        lines.append(f"| {draw['seed']} | {draw['status']} | {values} |")
    lines += [
        "",
        "## Environment",
        "",
        "```json",
        json.dumps(record["environment"], indent=2, sort_keys=True),
        "```",
        "",
    ]
    return "\n".join(lines)


def write_summary(summary: dict, directory: Path) -> Path:
    path = directory / SUMMARY_NAME
    with open(path, "x", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, allow_nan=False)
        fh.write("\n")
    return path
