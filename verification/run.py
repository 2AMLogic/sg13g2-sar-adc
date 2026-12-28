#!/usr/bin/env python3
"""Run the cocotb + Icarus Verilog regression for ``rtl/sar_ctrl.v``.

    python3 verification/run.py                 # build with iverilog, run cocotb
    python3 verification/run.py --verbose
    python3 verification/run.py --require-tools # a missing tool is exit 2, not a skip

Exit status: 0 every test passed, 1 a test failed or the build or simulator
errored, 2 the tools are missing and ``--require-tools`` was given. Without
``--require-tools`` a missing ``iverilog`` or ``cocotb`` is a *skip*: the
runner prints ``SKIP: <reason>`` and exits 0, so a PDK-free unit-test job can
call it and stay green. The reason is an explicit string
(:data:`SKIP_ICARUS` / :data:`SKIP_COCOTB`), never a bare "ok".

The regression runs once per value in :data:`SAMPLE_CYCLES_VALUES` (the
controller's sample-window parameter), and passes only if every run passes.

The testbench is cocotb (``verification/sar_ctrl_cocotb.py``) against the
``sar_ctrl_tb`` toplevel in ``verification/sar_ctrl_tb.v``, compiled with
``iverilog -g2012``. Build products go to
``verification/sim_build/sample<SAMPLE_CYCLES>/`` (git-ignored). Standard library only apart from cocotb itself.
"""

from __future__ import annotations

import argparse
import importlib
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

#: Everything the simulator compiles: the controller, its ideal comparator
#: stand-in and the loop-closing toplevel.
SOURCES = (
    REPO_ROOT / "rtl" / "sar_ctrl.v",
    REPO_ROOT / "rtl" / "models" / "comparator_ideal.v",
    HERE / "sar_ctrl_tb.v",
)
TOPLEVEL = "sar_ctrl_tb"
TEST_MODULE = "sar_ctrl_cocotb"
BUILD_ARGS = ("-g2012", "-Wall")
DEFAULT_BUILD_DIR = HERE / "sim_build"
RESULTS_XML = "results.xml"
#: The ``SAMPLE_CYCLES`` values the regression runs at: the controller's
#: default and the longer window its integrator uses.
SAMPLE_CYCLES_VALUES = (1, 4)
#: Tells the testbench which value was asked for. It is checked against what the
#: simulator observes, so a build that kept the default fails.
SAMPLE_CYCLES_ENV = "SAR_SAMPLE_CYCLES"

SKIP_ICARUS = "iverilog not found on PATH; the cocotb + Icarus regression was skipped"
SKIP_COCOTB = "cocotb is not importable (pip install cocotb); the cocotb + Icarus regression was skipped"
SKIP_COCOTB_RUNNER = (
    "this cocotb has no runner module (needs cocotb >= 1.9); the cocotb + Icarus "
    "regression was skipped"
)


def missing_tools() -> list[str]:
    """Explicit skip reasons for every tool the regression needs and lacks."""
    reasons: list[str] = []
    if shutil.which("iverilog") is None:
        reasons.append(SKIP_ICARUS)
    try:
        importlib.import_module("cocotb")
    except ImportError:
        reasons.append(SKIP_COCOTB)
    else:
        try:
            load_runner()
        except ImportError:
            reasons.append(SKIP_COCOTB_RUNNER)
    return reasons


def load_runner():
    """``get_runner`` from whichever module this cocotb keeps it in."""
    try:
        return importlib.import_module("cocotb_tools.runner").get_runner   # cocotb >= 2.0
    except ImportError:
        return importlib.import_module("cocotb.runner").get_runner          # cocotb 1.9


def verdict(results_xml: Path) -> tuple[int, str]:
    """``(exit code, one-line summary)`` from a cocotb JUnit results file.

    Counted from the ``<testcase>`` elements, not the suite's count
    attributes: cocotb 1.x omits those from the ``testsuite`` element, and a
    missing attribute read as 0 would turn a failing run into a pass. A run
    passes only when at least one test ran and none failed, errored or was
    skipped -- a skipped test is not a pass.
    """
    try:
        root = ElementTree.parse(results_xml).getroot()
    except (OSError, ElementTree.ParseError) as exc:
        return 1, f"no usable test results in {results_xml}: {exc}"
    cases = list(root.iter("testcase"))
    counts = {
        "tests": len(cases),
        "failures": sum(1 for case in cases if case.find("failure") is not None),
        "errors": sum(1 for case in cases if case.find("error") is not None),
        "skipped": sum(1 for case in cases if case.find("skipped") is not None),
    }
    summary = (
        f"{counts['tests']} test(s): {counts['failures']} failed, {counts['errors']} errored, "
        f"{counts['skipped']} skipped"
    )
    passed = counts["tests"] > 0 and not (counts["failures"] or counts["errors"] or counts["skipped"])
    return (0 if passed else 1), summary


def _results_written(test_dir: Path) -> Path | None:
    """The most recently written JUnit file under ``test_dir``, if any: under
    pytest cocotb picks the file name itself, so it cannot be assumed."""
    found = sorted(test_dir.glob("*.xml"), key=lambda path: path.stat().st_mtime)
    return found[-1] if found else None


def run(build_dir: Path = DEFAULT_BUILD_DIR, verbose: bool = False, get_runner=None) -> int:
    """Build and run the regression at every ``SAMPLE_CYCLES`` value; returns
    the exit status (1 on any failure)."""
    status = 0
    for sample_cycles in SAMPLE_CYCLES_VALUES:
        print(f"--- SAMPLE_CYCLES = {sample_cycles}", flush=True)
        code, _ = run_results(
            Path(build_dir) / f"sample{sample_cycles}",
            verbose=verbose,
            get_runner=get_runner,
            sample_cycles=sample_cycles,
        )
        status = max(status, code)
    return status


def run_results(
    build_dir: Path = DEFAULT_BUILD_DIR,
    verbose: bool = False,
    get_runner=None,
    sources=SOURCES,
    sample_cycles: int = SAMPLE_CYCLES_VALUES[0],
) -> tuple[int, Path | None]:
    """Build and run at one ``SAMPLE_CYCLES``; returns ``(exit status, results file)``.

    The results file is ``None`` when the build or the simulator failed, so a
    caller can tell a failing test apart from a run that never got that far.
    ``sources`` is what gets compiled (the negative controls swap in a broken
    controller).

    ``get_runner`` defaults to :func:`load_runner`; the hermetic unit tests
    inject a stand-in so this function's calls are checked without a simulator.

    cocotb's runner exports the *caller's* ``sys.path`` as the simulator's
    ``PYTHONPATH``, so the testbench directory is put on ``sys.path`` for the
    duration of the run (``python verification/run.py`` gets that for free;
    a test process that imports this module does not). cocotb's runner may
    also exit the process on a simulator failure, which is turned into a
    verdict read from whatever results were written; a non-zero exit
    status is never turned into a pass by those results.
    """
    get_runner = get_runner if get_runner is not None else load_runner()
    build_dir = Path(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    test_dir = Path(tempfile.mkdtemp(prefix="run-", dir=build_dir))
    results = test_dir / RESULTS_XML
    runner = get_runner("icarus")
    saved_path = list(sys.path)
    sys.path.insert(0, str(HERE))
    exit_failed = False
    try:
        runner.build(
            sources=list(sources),
            hdl_toplevel=TOPLEVEL,
            build_dir=build_dir,
            build_args=list(BUILD_ARGS),
            parameters={"SAMPLE_CYCLES": sample_cycles},
            always=True,
            verbose=verbose,
        )
        # No results_xml on purpose: under pytest cocotb's runner insists on
        # naming the file itself (1.x asserts it was not set, 2.x wants it
        # absolute), so the path it reports back is what gets read.
        written = runner.test(
            test_module=TEST_MODULE,
            hdl_toplevel=TOPLEVEL,
            build_dir=build_dir,
            test_dir=test_dir,
            extra_env={SAMPLE_CYCLES_ENV: str(sample_cycles)},
            verbose=verbose,
        )
    except SystemExit as exc:
        print(f"FAIL: cocotb's runner exited (code {exc.code!r}); reading any results it wrote")
        written = _results_written(test_dir) or results
        # Passing XML never excuses a failing simulator: the results are read
        # for diagnostics, but a non-zero exit status stays a failed run.
        exit_failed = exc.code not in (None, 0)
    except Exception as exc:  # a build or simulator failure is a failed run
        print(f"FAIL: cocotb + Icarus regression did not complete: {type(exc).__name__}: {exc}")
        return 1, None
    finally:
        sys.path[:] = saved_path
    code, summary = verdict(Path(written))
    if exit_failed and code == 0:
        code, summary = 1, f"the simulator exited unsuccessfully although the results read: {summary}"
    print(("ok: " if code == 0 else "FAIL: ") + summary + f" ({Path(written)})")
    return code, None if exit_failed else Path(written)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--build-dir", default=str(DEFAULT_BUILD_DIR),
                        help="where the simulator build and results go")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--require-tools", action="store_true",
                        help="exit 2 instead of skipping when iverilog or cocotb is missing")
    args = parser.parse_args(argv)
    missing = missing_tools()
    if missing:
        for reason in missing:
            print(f"SKIP: {reason}")
        return 2 if args.require_tools else 0
    return run(Path(args.build_dir), verbose=args.verbose)


if __name__ == "__main__":
    sys.exit(main())
