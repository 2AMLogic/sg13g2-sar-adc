"""Hermetic unit tests for ``verification/run.py`` -- the cocotb + Icarus
runner. No simulator and no cocotb are needed: tool probes are mocked and
the runner is driven through a stand-in, so what is pinned here is the
contract around the simulator:

* a missing ``iverilog`` or ``cocotb`` is an explicit skip string, printed
  and exiting 0 (or 2 with ``--require-tools``) -- never a bare "ok";
* the build gets exactly the controller, its comparator stand-in and the
  testbench toplevel, as Verilog-2012;
* the verdict is counted from the ``<testcase>`` elements of the JUnit file
  (cocotb 1.x writes no count attributes), and a skipped or absent test is
  not a pass.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SIM_DIR = TESTS_DIR.parent
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import environment  # noqa: E402

run = environment.load_verification_runner()


def junit(cases):
    """A cocotb-1.9-shaped JUnit file (no count attributes on the suite)."""
    body = "".join(f'<testcase classname="c" name="t{i}">{children}</testcase>'
                   for i, (children, _tag) in enumerate(cases))
    return f'<testsuites name="results"><testsuite name="all" package="all">{body}</testsuite></testsuites>'


CASES = {
    "pass": ("", None),
    "fail": ('<failure message="x" />', "failure"),
    "error": ('<error message="x" />', "error"),
    "skip": ('<skipped message="x" />', "skipped"),
}


class FakeRunner:
    """Records how the runner is driven and writes a JUnit file where cocotb
    would (``<test_dir>/<results_name>``); ``junit_text`` None writes nothing."""

    def __init__(self, junit_text, *, fail_build=False, exit_test=None, results_name=None):
        self.junit_text = junit_text
        self.fail_build = fail_build
        self.exit_test = exit_test
        self.results_name = results_name
        self.calls: dict[str, dict] = {}
        self.search_path: list[str] = []

    def build(self, **kwargs):
        self.calls["build"] = kwargs
        self.search_path.append(sys.path[0])
        if self.fail_build:
            raise RuntimeError("iverilog: syntax error")

    def test(self, **kwargs):
        self.calls["test"] = kwargs
        self.search_path.append(sys.path[0])
        target = Path(kwargs["test_dir"]) / (self.results_name or kwargs.get("results_xml")
                                             or run.RESULTS_XML)
        if self.junit_text is not None:
            target.write_text(self.junit_text)
        if self.exit_test is not None:
            raise SystemExit(self.exit_test)
        return str(target)


class TestMissingTools(unittest.TestCase):
    def test_skip_reasons_are_explicit_strings(self):
        for reason in (run.SKIP_ICARUS, run.SKIP_COCOTB, run.SKIP_COCOTB_RUNNER):
            with self.subTest(reason=reason):
                self.assertIsInstance(reason, str)
                self.assertIn("skipped", reason)
                self.assertIn("cocotb", reason)
        self.assertIn("iverilog", run.SKIP_ICARUS)

    def _probes(self, which="/usr/bin/iverilog", importable=("cocotb", "cocotb_tools.runner")):
        def import_module(name, *args, **kwargs):
            if name in importable:
                return SimpleNamespace(get_runner=lambda simulator: FakeRunner(None))
            raise ImportError(name)

        return (mock.patch.object(run.shutil, "which", return_value=which),
                mock.patch.object(run.importlib, "import_module", side_effect=import_module))

    def test_everything_present(self):
        which, imports = self._probes()
        with which, imports:
            self.assertEqual(run.missing_tools(), [])

    def test_missing_iverilog_is_reported(self):
        which, imports = self._probes(which=None)
        with which, imports:
            self.assertEqual(run.missing_tools(), [run.SKIP_ICARUS])

    def test_missing_cocotb_is_reported(self):
        def import_module(name, *args, **kwargs):
            raise ImportError(name)

        with mock.patch.object(run.shutil, "which", return_value="/usr/bin/iverilog"), \
                mock.patch.object(run.importlib, "import_module", side_effect=import_module):
            self.assertEqual(run.missing_tools(), [run.SKIP_COCOTB])

    def test_cocotb_without_a_runner_module_is_reported(self):
        which, imports = self._probes(importable=("cocotb",))
        with which, imports:
            self.assertEqual(run.missing_tools(), [run.SKIP_COCOTB_RUNNER])

    def test_both_missing_are_both_reported(self):
        def import_module(name, *args, **kwargs):
            raise ImportError(name)

        with mock.patch.object(run.shutil, "which", return_value=None), \
                mock.patch.object(run.importlib, "import_module", side_effect=import_module):
            self.assertEqual(run.missing_tools(), [run.SKIP_ICARUS, run.SKIP_COCOTB])

    def test_load_runner_prefers_cocotb_tools_and_falls_back(self):
        seen = []

        def import_module(name, *args, **kwargs):
            seen.append(name)
            if name == "cocotb_tools.runner":
                return SimpleNamespace(get_runner="new")
            return SimpleNamespace(get_runner="old")

        with mock.patch.object(run.importlib, "import_module", side_effect=import_module):
            self.assertEqual(run.load_runner(), "new")
        self.assertEqual(seen, ["cocotb_tools.runner"])

        seen.clear()

        def import_module(name, *args, **kwargs):
            seen.append(name)
            if name == "cocotb_tools.runner":
                raise ImportError(name)
            return SimpleNamespace(get_runner="old")

        with mock.patch.object(run.importlib, "import_module", side_effect=import_module):
            self.assertEqual(run.load_runner(), "old")
        self.assertEqual(seen, ["cocotb_tools.runner", "cocotb.runner"])

    def test_main_skips_with_exit_zero_and_prints_the_reason(self):
        out = io.StringIO()
        with mock.patch.object(run, "missing_tools", return_value=[run.SKIP_ICARUS]), \
                mock.patch.object(run, "run") as simulate, contextlib.redirect_stdout(out):
            self.assertEqual(run.main([]), 0)
        simulate.assert_not_called()
        self.assertIn(f"SKIP: {run.SKIP_ICARUS}", out.getvalue())
        self.assertNotIn("ok", out.getvalue())

    def test_main_require_tools_turns_a_skip_into_exit_two(self):
        out = io.StringIO()
        with mock.patch.object(run, "missing_tools", return_value=[run.SKIP_ICARUS]), \
                mock.patch.object(run, "run") as simulate, contextlib.redirect_stdout(out):
            self.assertEqual(run.main(["--require-tools"]), 2)
        simulate.assert_not_called()

    def test_main_runs_when_the_tools_are_present(self):
        for argv, expected in (([], run.DEFAULT_BUILD_DIR), (["--verbose"], run.DEFAULT_BUILD_DIR),
                               (["--build-dir", "/tmp/x"], Path("/tmp/x"))):
            with self.subTest(argv=argv):
                with mock.patch.object(run, "missing_tools", return_value=[]), \
                        mock.patch.object(run, "run", return_value=0) as simulate:
                    self.assertEqual(run.main(argv), 0)
                simulate.assert_called_once_with(expected, verbose=bool("--verbose" in argv))


class TestVerdict(unittest.TestCase):
    def _verdict(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.xml"
            path.write_text(text)
            return run.verdict(path)

    def test_counts_from_cocotb_2_x_with_count_attributes(self):
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<testsuites name="cocotb tests"><testsuite name="sar_ctrl_cocotb" errors="0" '
            'failures="0" skipped="0" tests="2">'
            '<testcase classname="c" name="a" /><testcase classname="c" name="b" />'
            "</testsuite></testsuites>"
        )
        self.assertEqual(self._verdict(xml), (0, "2 test(s): 0 failed, 0 errored, 0 skipped"))

    def test_counts_from_cocotb_1_x_without_count_attributes(self):
        """cocotb 1.9 omits the suite's count attributes: a run with three
        failures must not read as "0 tests"."""
        xml = junit([CASES["pass"], CASES["fail"], CASES["pass"], CASES["fail"],
                     CASES["pass"], CASES["fail"]])
        self.assertEqual(self._verdict(xml), (1, "6 test(s): 3 failed, 0 errored, 0 skipped"))

    def test_errors_and_skips_are_not_passes(self):
        code, summary = self._verdict(junit([CASES["pass"], CASES["error"]]))
        self.assertEqual((code, summary), (1, "2 test(s): 0 failed, 1 errored, 0 skipped"))
        code, summary = self._verdict(junit([CASES["pass"], CASES["skip"]]))
        self.assertEqual((code, summary), (1, "2 test(s): 0 failed, 0 errored, 1 skipped"))

    def test_no_tests_is_a_failure(self):
        self.assertEqual(self._verdict('<testsuites name="results"><testsuite name="all" /></testsuites>'),
                         (1, "0 test(s): 0 failed, 0 errored, 0 skipped"))

    def test_missing_or_unreadable_results_are_a_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, summary = run.verdict(Path(tmp) / "results.xml")
            self.assertEqual(code, 1)
            self.assertIn("no usable test results", summary)
            broken = Path(tmp) / "broken.xml"
            broken.write_text("<testsuites><testcase>")
            code, summary = run.verdict(broken)
            self.assertEqual(code, 1)
            self.assertIn("no usable test results", summary)


class TestRun(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _run(self, cases=(CASES["pass"],) * 6, **runner_options):
        fake = FakeRunner(junit(list(cases)), **runner_options)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = run.run(self.tmp / "build", get_runner=lambda simulator: fake)
        return code, fake, out.getvalue()

    def test_build_and_test_arguments(self):
        code, fake, text = self._run()
        self.assertEqual(code, 0)
        self.assertIn("ok: 6 test(s)", text)
        # The fake keeps the last call: the last SAMPLE_CYCLES value.
        last = run.SAMPLE_CYCLES_VALUES[-1]
        build_dir = self.tmp / "build" / f"sample{last}"
        build = fake.calls["build"]
        self.assertEqual(build["sources"], list(run.SOURCES))
        self.assertEqual(build["hdl_toplevel"], run.TOPLEVEL)
        self.assertEqual(build["build_args"], ["-g2012", "-Wall"])
        self.assertTrue(build["always"])
        self.assertEqual(Path(build["build_dir"]), build_dir)
        self.assertEqual(build["parameters"], {"SAMPLE_CYCLES": last})
        test = fake.calls["test"]
        self.assertEqual(test["test_module"], run.TEST_MODULE)
        self.assertEqual(test["hdl_toplevel"], run.TOPLEVEL)
        # cocotb names the results file itself under pytest, so none is given.
        self.assertNotIn("results_xml", test)
        self.assertEqual(Path(test["build_dir"]), build_dir)
        self.assertEqual(Path(test["test_dir"]).parent, build_dir)
        self.assertEqual(test["plusargs"], [f"+SAR_SAMPLE_CYCLES={last}"])
        self.assertTrue(Path(test["test_dir"]).is_dir())

    def test_a_netlist_alone_selects_the_gate_setup(self):
        netlist = self.tmp / "netlist.v"
        fake = FakeRunner(junit([CASES["pass"]]))
        with contextlib.redirect_stdout(io.StringIO()):
            code, _ = run.run_results(
                self.tmp / "build", get_runner=lambda simulator: fake, netlist=netlist
            )
        self.assertEqual(code, 0)
        build = fake.calls["build"]
        self.assertEqual(build["sources"], run.netlist_sources(netlist))
        self.assertNotIn(run.RTL, build["sources"])
        self.assertEqual(build["build_args"], ["-g2012", "-Wall", "-DGATE_NETLIST"])
        self.assertEqual(build["parameters"], {"SAMPLE_CYCLES": 4})
        self.assertEqual(fake.calls["test"]["plusargs"], ["+SAR_SAMPLE_CYCLES=4"])

    def test_a_netlist_run_rejects_rtl_only_settings(self):
        get_runner = mock.Mock(side_effect=AssertionError("invalid settings reached the simulator"))
        for setting in ({"sample_cycles": 4}, {"rtl": self.tmp / "sar_ctrl.v"}, {"rtl": run.RTL}):
            with self.subTest(setting=setting), self.assertRaises(ValueError):
                run.run_results(
                    self.tmp / "build",
                    netlist=self.tmp / "netlist.v",
                    get_runner=get_runner,
                    **setting,
                )

    def test_a_substituted_controller_replaces_only_the_rtl(self):
        copy = self.tmp / "sar_ctrl.v"
        fake = FakeRunner(junit([CASES["pass"]]))
        with contextlib.redirect_stdout(io.StringIO()):
            run.run_results(self.tmp / "build", get_runner=lambda simulator: fake, rtl=copy)
        self.assertEqual(fake.calls["build"]["sources"], [copy, *run.SOURCES[1:]])
        self.assertEqual(fake.calls["build"]["build_args"], ["-g2012", "-Wall"])

    def test_failing_results_exit_one(self):
        cases = [CASES["pass"]] * 5 + [CASES["fail"]]
        code, _, text = self._run(cases)
        self.assertEqual(code, 1)
        self.assertIn("FAIL: 6 test(s): 1 failed", text)

    def test_both_sample_cycles_values_are_run_and_one_failure_fails(self):
        self.assertEqual(run.SAMPLE_CYCLES_VALUES, (1, 4))
        for bad in run.SAMPLE_CYCLES_VALUES:
            with self.subTest(failing=bad):
                seen = []

                def get_runner(simulator, bad=bad, seen=seen):
                    value = run.SAMPLE_CYCLES_VALUES[len(seen)]
                    seen.append(value)
                    return FakeRunner(junit([CASES["fail" if value == bad else "pass"]]))

                with contextlib.redirect_stdout(io.StringIO()):
                    code = run.run(self.tmp / "build", get_runner=get_runner)
                self.assertEqual(code, 1)
                self.assertEqual(seen, list(run.SAMPLE_CYCLES_VALUES))

    def test_a_build_exception_is_a_failed_run(self):
        code, fake, text = self._run(fail_build=True)
        self.assertEqual(code, 1)
        self.assertIn("FAIL: cocotb + Icarus regression did not complete: RuntimeError", text)
        self.assertNotIn("test", fake.calls)

    def test_the_testbench_directory_is_on_sys_path_only_during_the_run(self):
        """cocotb's runner hands the caller's sys.path to the simulator as
        PYTHONPATH, so the test module's directory must be there while it runs."""
        before = list(sys.path)
        code, fake, text = self._run()
        self.assertEqual(code, 0)
        self.assertIn("ok: 6 test(s)", text)
        self.assertIn(str(self.tmp / "build"), text)
        self.assertEqual(fake.search_path, [str(run.HERE)] * 2 * len(run.SAMPLE_CYCLES_VALUES))
        self.assertEqual(sys.path, before)

    def test_a_runner_system_exit_is_a_verdict_not_a_dead_process(self):
        """cocotb's runner exits the process on a simulator failure (and, on
        1.x, on any failing test); the caller must get a status instead."""
        out = io.StringIO()
        fake = FakeRunner(junit([CASES["pass"], CASES["fail"]]), exit_test=1)
        with contextlib.redirect_stdout(out):
            code = run.run(self.tmp / "build", get_runner=lambda simulator: fake)
        self.assertEqual(code, 1)
        self.assertIn("runner exited (code 1)", out.getvalue())
        self.assertIn("FAIL: 2 test(s): 1 failed", out.getvalue())
        out = io.StringIO()
        fake = FakeRunner(None, exit_test=3)
        with contextlib.redirect_stdout(out):
            code = run.run(self.tmp / "build", get_runner=lambda simulator: fake)
        self.assertEqual(code, 1)
        self.assertIn("runner exited (code 3)", out.getvalue())
        self.assertIn("FAIL: no usable test results", out.getvalue())
        # Under pytest cocotb names the file itself and 1.x exits on a failing
        # test: the file is found by its extension, not by an assumed name.
        out = io.StringIO()
        fake = FakeRunner(junit([CASES["fail"]]), exit_test=1,
                          results_name="test_cocotb_regression_passes.result.xml")
        with contextlib.redirect_stdout(out):
            code = run.run(self.tmp / "build", get_runner=lambda simulator: fake)
        self.assertEqual(code, 1)
        self.assertIn("FAIL: 1 test(s): 1 failed", out.getvalue())

    def test_failing_simulator_exit_is_not_excused_by_passing_results(self):
        """cocotb 1.9.2: every test passes, then the simulator process exits
        non-zero; the run is a failure and says why."""
        for exit_code in (3, "vvp failed"):
            with self.subTest(code=exit_code):
                out = io.StringIO()
                fake = FakeRunner(junit([CASES["pass"]] * 6), exit_test=exit_code)
                with contextlib.redirect_stdout(out):
                    code = run.run(self.tmp / "build", get_runner=lambda simulator: fake)
                self.assertEqual(code, 1)
                self.assertNotIn("ok:", out.getvalue())
                self.assertIn("FAIL: the simulator exited unsuccessfully", out.getvalue())
                self.assertIn("6 test(s): 0 failed", out.getvalue())

    def test_clean_exit_with_passing_results_is_a_pass(self):
        for exit_code in (0, None):
            with self.subTest(code=exit_code):
                out = io.StringIO()
                fake = FakeRunner(junit([CASES["pass"]]), exit_test=exit_code)
                with contextlib.redirect_stdout(out):
                    code = run.run(self.tmp / "build", get_runner=lambda simulator: fake)
                self.assertEqual(code, 0)

    def test_results_written_finds_the_newest_xml(self):
        self.assertIsNone(run._results_written(self.tmp))
        (self.tmp / "old.xml").write_text("<a/>")
        newest = self.tmp / "new.result.xml"
        newest.write_text("<b/>")
        os.utime(self.tmp / "old.xml", (1000, 1000))
        os.utime(newest, (2000, 2000))
        self.assertEqual(run._results_written(self.tmp), newest)
        (self.tmp / "notes.txt").write_text("not a result")
        self.assertEqual(run._results_written(self.tmp), newest)

    def test_sources_and_test_module_exist(self):
        for source in run.SOURCES:
            with self.subTest(source=source):
                self.assertTrue(source.is_file(), source)
        self.assertEqual(run.SOURCES[0], run.REPO_ROOT / "rtl" / "sar_ctrl.v")
        self.assertEqual(run.SOURCES[1], run.REPO_ROOT / "rtl" / "models" / "comparator_ideal.v")
        self.assertEqual(run.SOURCES[2], run.HERE / "sar_ctrl_tb.v")
        self.assertTrue((run.HERE / f"{run.TEST_MODULE}.py").is_file())
        self.assertEqual(run.DEFAULT_BUILD_DIR, run.HERE / "sim_build")

    def test_build_dir_is_created(self):
        code, _, _ = self._run()
        self.assertEqual(code, 0)
        self.assertTrue((self.tmp / "build").is_dir())


if __name__ == "__main__":
    unittest.main()
