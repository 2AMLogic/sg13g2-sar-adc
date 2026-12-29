#!/usr/bin/env python3
"""Negative controls: the regression must fail on each broken controller.

    python3 verification/negative_controls.py
    python3 verification/negative_controls.py --netlist flow/sar_ctrl_synth.v

With ``--netlist`` the same rules apply to a synthesized netlist and the faults
in :data:`NETLIST_FAULTS`.

At each ``SAMPLE_CYCLES`` value the regression uses, runs the unmodified
``rtl/sar_ctrl.v`` (which must pass), then one broken copy per entry in
:data:`FAULTS` that applies at that value. A fault counts as caught only when the build and
the simulator succeed, every test of the unmodified run reports, none is
skipped, and the behavioural test named for the fault *fails*. A broken copy
that does not compile is not a catch.

Each fault is a set of text replacements applied to a copy of the RTL; the
tree's file is never written. A fragment that no longer occurs exactly once is
an error, so a fault cannot silently stop applying.

Exit status: 0 the controller passed and every fault was caught, 1 otherwise,
2 a tool is missing. There is no skip mode. Build products go to
``verification/sim_build/controls/`` (git-ignored).
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run as regression  # noqa: E402  (verification/run.py)

RTL = regression.REPO_ROOT / "rtl" / "sar_ctrl.v"
DEFAULT_BUILD_DIR = regression.DEFAULT_BUILD_DIR / "controls"


class Fault(NamedTuple):
    name: str
    #: The behavioural test that must fail.
    caught_by: str
    #: ``(fragment of the RTL, its replacement)`` pairs.
    edits: tuple[tuple[str, str], ...]
    #: The ``SAMPLE_CYCLES`` values at which the fault changes behaviour.
    sample_cycles: tuple[int, ...] = regression.SAMPLE_CYCLES_VALUES


FAULTS = (
    Fault(
        "lsb_first_search",
        "test_bit_cycling_is_msb_first",
        (
            ("bit_idx   <= MSB_IDX;\n                        dac       <= ONE << MSB_IDX;",
             "bit_idx   <= {IDX_W{1'b0}};\n                        dac       <= ONE;"),
            ("if (bit_idx == 0) begin", "if (bit_idx == MSB_IDX) begin"),
            ("<= bit_idx - 1'b1;", "<= bit_idx + 1'b1;"),
            ("dac[bit_idx - 1] <= 1'b1;", "dac[bit_idx + 1] <= 1'b1;"),
        ),
    ),
    Fault(
        "sample_window_one_cycle_long",
        "test_sample_window_width_and_held_input",
        (
            ("? $clog2(SAMPLE_CYCLES) : 1;", "? $clog2(SAMPLE_CYCLES) + 1 : 1;"),
            ("CNT_LOAD = SAMPLE_CYCLES[CNT_W-1:0] - 1'b1;",
             "CNT_LOAD = SAMPLE_CYCLES[CNT_W-1:0];"),
        ),
    ),
    Fault(
        "sample_window_glitches",
        "test_back_to_back_sample_interval",
        (
            ("end else begin\n            case (state)",
             "end else begin\n            sample_en <= 1'b0;\n            case (state)"),
            ("sample_cnt <= sample_cnt - 1'b1;",
             "sample_cnt <= sample_cnt - 1'b1;\n                        sample_en  <= 1'b1;"),
        ),
        sample_cycles=(4,),   # only a multi-cycle window counts down while high
    ),
    Fault(
        "sample_window_ignores_parameter",
        "test_sample_window_width_and_held_input",
        (("if (sample_cnt == {CNT_W{1'b0}}) begin", "if (1'b1) begin"),),
        sample_cycles=(4,),   # at 1 this is the correct controller
    ),
    Fault(
        "sample_window_one_cycle_short",
        "test_sample_window_width_and_held_input",
        (("if (sample_cnt == {CNT_W{1'b0}}) begin",
          "if (sample_cnt <= {{(CNT_W-1){1'b0}}, 1'b1}) begin"),),
        sample_cycles=(4,),   # a one-cycle window cannot be shortened
    ),
    Fault(
        "valid_ignores_ready",
        "test_valid_is_held_until_ready",
        (("if (ready) begin", "if (1'b1) begin"),),
    ),
    Fault(
        "lost_lsb_decision",
        "test_conversion_resolves_every_code_region",
        (("data  <= cmp ? dac : (dac & ~mask);", "data  <= dac;"),),
    ),
    Fault(
        "start_restarts_mid_conversion",
        "test_start_is_ignored_while_busy",
        (
            ("endcase",
             "endcase\n"
             "            if (state == TRIAL && start) begin\n"
             "                state     <= SAMPLE;\n"
             "                sample_en <= 1'b1;\n"
             "            end"),
        ),
    ),
    Fault(
        "off_by_one_result",
        "test_conversion_resolves_every_code_region",
        (("data  <= cmp ? dac : (dac & ~mask);",
          "data  <= (cmp ? dac : (dac & ~mask)) + 1'b1;"),),
    ),
)


#: Faults planted in the synthesized netlist: each cuts one output loose from
#: the flip-flop that drives it and ties it low. The netlist still compiles.
NETLIST_FAULTS = tuple(
    Fault(
        name,
        caught_by,
        ((f".Q({net})", ".Q()"), ("endmodule", f"  assign {net} = 1'b0;\nendmodule")),
        sample_cycles=(regression.NETLIST_SAMPLE_CYCLES,),
    )
    for name, caught_by, net in (
        ("netlist_result_lsb_stuck_low", "test_conversion_resolves_every_code_region", "data[0]"),
        ("netlist_sample_en_stuck_low", "test_sample_window_width_and_held_input", "sample_en"),
    )
)


def apply(fault: Fault, rtl: str) -> str:
    """``rtl`` with ``fault`` in it; ``ValueError`` if it no longer applies."""
    for old, new in fault.edits:
        found = rtl.count(old)
        if found != 1:
            raise ValueError(
                f"fault {fault.name!r} no longer applies: expected {old!r} once, found {found}"
            )
        rtl = rtl.replace(old, new)
    return rtl


def outcomes(results_xml: Path) -> dict[str, str]:
    """``{test name: "passed" | "failure" | "error" | "skipped"}``."""
    found = {}
    for case in ElementTree.parse(results_xml).getroot().iter("testcase"):
        found[case.get("name")] = next(
            (tag for tag in ("skipped", "error", "failure") if case.find(tag) is not None),
            "passed",
        )
    return found


def escaped(fault: Fault, code: int, results: Path | None, tests: set[str]) -> str | None:
    """Why this run does not count as catching ``fault``; ``None`` if it does."""
    if results is None:
        return "the build or the simulator failed"
    if code != 1:
        return f"the run exited {code}, not 1"
    seen = outcomes(results)
    if set(seen) != tests:
        return f"not every test reported: {sorted(tests ^ set(seen))}"
    if "skipped" in seen.values():
        return "a test was skipped"
    if seen.get(fault.caught_by) != "failure":
        return f"{fault.caught_by} did not fail"
    return None


def run_copy(rtl: str, build_dir: Path, sample_cycles: int) -> tuple[int, Path | None]:
    """Run the regression with ``rtl`` in place of ``rtl/sar_ctrl.v``."""
    build_dir.mkdir(parents=True, exist_ok=True)
    copy = build_dir / RTL.name
    copy.write_text(rtl, encoding="utf-8")
    sources = [copy if source == RTL else source for source in regression.SOURCES]
    return regression.run_results(build_dir, sources=sources, sample_cycles=sample_cycles)


def run_netlist_copy(netlist: str, build_dir: Path) -> tuple[int, Path | None]:
    """Run the regression on a copy holding the netlist text ``netlist``."""
    build_dir.mkdir(parents=True, exist_ok=True)
    copy = build_dir / "netlist.v"
    copy.write_text(netlist, encoding="utf-8")
    return regression.run_results(
        build_dir,
        sources=regression.netlist_sources(copy),
        sample_cycles=regression.NETLIST_SAMPLE_CYCLES,
        gate=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--build-dir", default=str(DEFAULT_BUILD_DIR),
                        help="where the broken copies, builds and results go")
    parser.add_argument("--netlist", help="plant faults in this netlist instead of the RTL")
    args = parser.parse_args(argv)
    missing = regression.missing_tools() + (regression.missing_models() if args.netlist else [])
    if missing:
        for reason in missing:
            print(f"ERROR: {reason}")
        return 2
    build_dir = Path(args.build_dir).resolve()
    if args.netlist:
        text = Path(args.netlist).read_text(encoding="utf-8")
        what, faults = "netlist", NETLIST_FAULTS
        values = (regression.NETLIST_SAMPLE_CYCLES,)
        run_text = lambda source, path, _cycles: run_netlist_copy(source, path)
    else:
        text = RTL.read_text(encoding="utf-8")
        what, faults = "controller", FAULTS
        values = regression.SAMPLE_CYCLES_VALUES
        run_text = run_copy

    report = []
    status = 0
    for sample_cycles in values:
        at = f"SAMPLE_CYCLES = {sample_cycles}"
        sample_dir = build_dir / f"sample{sample_cycles}"
        code, results = run_text(text, sample_dir / "unmodified", sample_cycles)
        if code != 0 or results is None:
            print(f"FAIL: the unmodified {what} does not pass at {at}; no control means anything")
            return 1
        tests = set(outcomes(results))
        report.append(f"passed: unmodified {what} at {at}")

        for fault in faults:
            if sample_cycles not in fault.sample_cycles:
                continue
            print(f"--- negative control: {fault.name} at {at}", flush=True)
            try:
                broken = apply(fault, text)
            except ValueError as exc:
                why = str(exc)
            else:
                why = escaped(
                    fault, *run_text(broken, sample_dir / fault.name, sample_cycles), tests
                )
            if why is None:
                report.append(f"caught: {fault.name} at {at} ({fault.caught_by} failed)")
            else:
                report.append(f"NOT CAUGHT: {fault.name} at {at}: {why}")
                status = 1
    print("\n".join(["--- negative controls", *report]))
    return status


if __name__ == "__main__":
    sys.exit(main())
