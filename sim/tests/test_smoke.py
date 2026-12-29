"""Smoke verification against the installed PDK and tools.

Unlike the rest of ``sim/tests`` these tests need IHP-Open-PDK, ngspice with
OSDI support, iverilog and cocotb. When one is missing the test *skips* with
an explicit reason (``environment.py``) so the PDK-free unit suite stays
green and the skip count says why. Nothing here is evidence about the ADC:
the numbers only prove the harness-to-PDK wiring and the digital sequence.

Analog (``sim/smoke-pdk`` through the real harness code path):

* the composed deck loads every corner library and OSDI model, the
  harness-owned ``vdd_val`` reaches the fragment, and the lv MOS device
  conducts -- a device whose model did not load is silently dropped by
  ngspice and would leave ``out`` at ``vdd``;
* the process corners move the operating point through the composed decks;
* local mismatch draws repeat for a given seed and vary across seeds.
  The plain ``tt`` operating point stays constant across seeds;
* the CLI's ``run`` and ``selftest`` (the corner-switching negative control);
* the fixture's recording policy: its manifest is disposable, so ``run``
  records nothing for it even with ``--subset-reason``, while the same grid
  under an ordinary manifest is recorded (``test_disposable.py`` checks the
  same thing without the PDK).

A second analog fixture, ``sim/smoke-cap-corners``, covers what that operating
point cannot. The operating point is the same at every capacitor corner, so
all of the above passing says nothing about whether the ``cap_*`` sections
reach the ``cap_cmim`` model. This fixture derives the capacitance from a
unit AC current and, through the same real harness code path, requires it
positive and ordered low, typical, high across ``cap_ff``, ``tt`` and
``cap_ss``. With every corner forced to typical (``corners.sabotage``, which
is what ``selftest`` and ``run --sabotage`` do) the three readings agree and
that ordering fails.

Digital: ``verification/run.py`` -- the cocotb + Icarus regression for
``rtl/sar_ctrl.v``.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SIM_DIR = TESTS_DIR.parent
for entry in (str(SIM_DIR), str(TESTS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import environment  # noqa: E402
from harness import cli, montecarlo, report, runner, testbench, toolchain  # noqa: E402
from harness.corners import build_grid, resolve_corners, sabotage, supply_points  # noqa: E402
from harness.pdk import PdkNotFound  # noqa: E402

SMOKE = SIM_DIR / "smoke-pdk"
CAP_SMOKE = SIM_DIR / "smoke-cap-corners"


class TestEnvironmentProbes(unittest.TestCase):
    """Hermetic: which conditions make the analog smoke skip, and with what reason."""

    class FakePdk:
        def __init__(self, missing=()):
            self._missing = list(missing)

        def missing_osdi(self):
            return list(self._missing)

    def _probe(self, *, pdk=None, which="/usr/bin/ngspice", version="ngspice-47 : Circuit"):
        found = self.FakePdk() if pdk is None else pdk

        def find(sim_dir=None):
            if found == "missing":
                raise PdkNotFound("not installed")
            return found

        with mock.patch.object(environment, "find_pdk", side_effect=find), \
                mock.patch.object(environment.shutil, "which", return_value=which), \
                mock.patch.object(runner, "ngspice_version", return_value=version):
            return environment.analog_environment()

    def test_skip_reasons_are_explicit_strings(self):
        for reason in (environment.SKIP_PDK, environment.SKIP_NGSPICE, environment.SKIP_OSDI):
            with self.subTest(reason=reason):
                self.assertIsInstance(reason, str)
                self.assertIn("skipped", reason)
        self.assertIn("skipped", environment.SKIP_NGSPICE_OLD.format(exe="x", version="v", floor=1))

    def test_a_missing_pdk_skips_and_names_the_error(self):
        pdk, reasons = self._probe(pdk="missing")
        self.assertIsNone(pdk)
        self.assertEqual(reasons, [f"{environment.SKIP_PDK} (PdkNotFound)"])

    def test_a_missing_ngspice_skips(self):
        pdk, reasons = self._probe(which=None)
        self.assertIsNone(pdk)
        self.assertEqual(reasons, [environment.SKIP_NGSPICE])

    def test_an_ngspice_below_the_pinned_floor_skips(self):
        """The floor is read from sim/toolchain.json, never hardcoded here."""
        pdk, reasons = self._probe(version="ngspice-42 : Circuit level simulation program")
        self.assertIsNone(pdk)
        self.assertEqual(len(reasons), 1)
        self.assertIn("/usr/bin/ngspice", reasons[0])
        self.assertIn("ngspice-42", reasons[0])
        self.assertIn(str(toolchain.load_pins(SIM_DIR)["ngspice_min_major"]), reasons[0])

    def test_an_unparseable_ngspice_banner_skips(self):
        pdk, reasons = self._probe(version="some other spice")
        self.assertIsNone(pdk)
        self.assertEqual(len(reasons), 1)

    def test_a_missing_osdi_library_skips_and_names_it(self):
        pdk, reasons = self._probe(pdk=self.FakePdk(["psp103.osdi", "r3_cmc.osdi"]))
        self.assertIsNone(pdk)
        self.assertEqual(reasons, [environment.SKIP_OSDI.format(missing="psp103.osdi, r3_cmc.osdi")])

    def test_everything_present_resolves_the_pdk(self):
        pdk, reasons = self._probe()
        self.assertEqual(reasons, [])
        self.assertIsInstance(pdk, self.FakePdk)

    def test_the_pinned_floor_itself_passes(self):
        floor = toolchain.load_pins(SIM_DIR)["ngspice_min_major"]
        pdk, reasons = self._probe(version=f"ngspice-{floor} : Circuit level simulation program")
        self.assertEqual(reasons, [])


class InstalledPdkCase(unittest.TestCase):
    """What both analog smokes share: the installed PDK, ngspice and the OSDI
    libraries, and a skip that names whatever is missing. Holds no tests."""

    FIXTURE = SMOKE

    def setUp(self):
        self.pdk, reasons = environment.analog_environment()
        if reasons:
            self.skipTest("; ".join(reasons))
        self.tmp = Path(tempfile.mkdtemp(prefix="smoke-pdk-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.tb = testbench.load(self.FIXTURE)
        self.workdirs = 0

    def _grid(self, corners):
        """One point per corner at the fixture's single temperature and supply."""
        return build_grid(corners, self.tb.temperatures_c,
                          supply_points(self.tb.nominal_supply_v, self.tb.supply_tolerance))

    def _point(self, corner):
        return self._grid(resolve_corners([corner]))[0]


class TestAnalogSmoke(InstalledPdkCase):
    """``sim/smoke-pdk``: the harness-to-PDK wiring."""

    def _run(self, corner, seed=None):
        self.workdirs += 1
        workdir = self.tmp / f"{self.workdirs}-{corner}-{seed}"
        # Reset re-elaborates the circuit so the model expressions use this seed.
        tb = self.tb if seed is None else dataclasses.replace(
            self.tb, analyses=(f"setseed {seed}", "reset", "op")
        )
        result = runner.run_point(tb, self.pdk, self._point(corner), workdir)
        self.assertEqual(result.status, "ok", f"{corner} seed={seed}: {result.message}")
        return result

    def _checks(self, result):
        summary = report.summarize([result], list(self.tb.measure))
        return report.evaluate_checks(self.tb.checks, [result], summary)

    def test_composed_deck_loads_every_model_and_the_device_conducts(self):
        result = self._run("tt")
        text = result.deck_path.read_text()
        lib_lines = [line for line in text.splitlines() if line.startswith(".lib ")]
        self.assertEqual(len(lib_lines), 3)
        for name in ("cornerMOSlv.lib", "cornerCAP.lib", "cornerRES.lib"):
            self.assertIn(name, text)
        for name in self.pdk.osdi:
            self.assertIn(f"pre_osdi {self.pdk.osdi_dir / name}\n", text)
        self.assertNotIn("Unknown model type", result.log_path.read_text())
        self.assertEqual(self._checks(result), [])
        # A dropped MOS device would leave `out` at vdd; the device is on.
        self.assertLess(result.measurements["vout"], result.measurements["vdd"] - 0.2)

    def test_process_corners_move_the_operating_point(self):
        results = {corner: self._run(corner) for corner in ("tt", "ff", "ss")}
        values = {corner: result.measurements["vout"] for corner, result in results.items()}
        self.assertEqual(len(set(values.values())), 3, values)
        for corner, result in results.items():
            with self.subTest(corner=corner):
                self.assertEqual(self._checks(result), [])

    def test_monte_carlo_population_and_its_negative_control(self):
        def population(corner, control):
            self.workdirs += 1
            point = self._point(corner)
            seeds = montecarlo.seed_list(1, 2)
            results = montecarlo.run_draws(
                self.tb, self.pdk, point, seeds, self.tmp / f"mc-{self.workdirs}")
            return montecarlo.summarize_draws(self.tb, point, seeds, results, control)

        first, again = (population("tt_mismatch", False) for _ in range(2))
        self.assertEqual(first["status"], "complete", first["failures"])
        values = [d["measurements"]["vout"] for d in first["draws"]]
        self.assertEqual(values, [d["measurements"]["vout"] for d in again["draws"]])
        self.assertNotEqual(values[0], values[1])
        control = population("tt", True)
        self.assertEqual(control["status"], "complete", control["control_problems"])

    def test_mismatch_draws_repeat_for_the_same_seed(self):
        for corner in ("tt", "tt_mismatch"):
            with self.subTest(corner=corner):
                first, second, first_repeat, second_repeat = (
                    self._run(corner, seed).measurements["vout"] for seed in (1, 2, 1, 2)
                )
                self.assertEqual(first, first_repeat, "seed 1 must reproduce vout")
                self.assertEqual(second, second_repeat, "seed 2 must reproduce vout")
                if corner == "tt_mismatch":
                    self.assertGreater(abs(first - second), 1e-6,
                                       "different seeds must change the local mismatch draw")
                else:
                    self.assertEqual(first, second, "plain tt must be independent of seed")

    def test_cli_run_and_selftest(self):
        for argv in (["run", str(SMOKE), "--no-write", "--workdir", str(self.tmp / "cli")],
                     ["selftest", str(SMOKE), "--corners", "tt,ff,ss",
                      "--workdir", str(self.tmp / "cli")]):
            with self.subTest(command=argv[0]):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = cli.main(argv)
                self.assertEqual(code, 0, f"{argv[0]}:\n{out.getvalue()}\n{err.getvalue()}")
                self.assertIn("ok", out.getvalue())
        self.assertTrue((self.tmp / "cli").is_dir())

    def test_smoke_leaves_no_evidence_behind(self):
        """A smoke is not evidence: running it adds nothing under the experiment.

        Judged by what this test's own invocations created, not by what is
        there: the documented CLI examples leave the git-ignored ``_build``
        and ``_selftest`` scratch directories behind, and that must not break
        the suite.
        """
        def tree():
            return {path.relative_to(SMOKE).as_posix() for path in SMOKE.rglob("*")
                    if "__pycache__" not in path.parts}

        before = tree()
        self._run("tt")
        self.assertEqual(tree() - before, set())
        for name in (report.RECORDS_DIR, report.EVIDENCE_DIR, report.SNAPSHOT_DIR):
            if name not in {entry.split("/")[0] for entry in before}:
                self.assertFalse((SMOKE / name).exists(), name)

    def _fixture_copy(self, name, *, disposable=True):
        """The committed testbench copied to ``<tmp>/<name>/``, so a recording
        regression cannot write into the committed experiment. With
        ``disposable=False`` the declaration is dropped: an ordinary manifest
        with the same fragment and the same one-point grid."""
        experiment = self.tmp / name
        shutil.copytree(SMOKE / testbench.TESTBENCH_DIRNAME,
                        experiment / testbench.TESTBENCH_DIRNAME)
        if not disposable:
            path = experiment / testbench.TESTBENCH_DIRNAME / testbench.MANIFEST_NAME
            manifest = json.loads(path.read_text())
            del manifest["disposable"]
            path.write_text(json.dumps(manifest, indent=2) + "\n")
        return experiment

    def _cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_cli_run_never_records_the_smoke(self):
        """``run`` without ``--no-write`` -- bare, then with the subset reason
        that admits an ordinary one-corner run into the record trail -- still
        leaves nothing but its scratch workspace."""
        reason = ("--subset-reason", "harness bring-up")
        for name, flags in (("bare", ()), ("reasoned", reason)):
            with self.subTest(flags=flags):
                experiment = self._fixture_copy(name)
                code, out, err = self._cli("run", str(experiment), *flags)
                self.assertEqual(code, 0, f"{out}\n{err}")
                self.assertIn(f"scratch workspace: {experiment / '_build'}", out)
                self.assertIn("1/1 points ok", out)
                self.assertIn("nothing recorded", out)
                self.assertEqual({path.name for path in experiment.iterdir()},
                                 {testbench.TESTBENCH_DIRNAME, "_build"})
        # Positive control: without the declaration the same run is recorded.
        ordinary = self._fixture_copy("ordinary", disposable=False)
        code, out, err = self._cli("run", str(ordinary), *reason)
        self.assertEqual(code, 0, f"{out}\n{err}")
        records = list((ordinary / report.RECORDS_DIR).glob("*.md"))
        self.assertEqual(len(records), 1, out)
        record_id = records[0].stem
        self.assertTrue((ordinary / report.EVIDENCE_DIR / record_id / "tt_27c_1.20v.log").is_file())
        self.assertFalse((ordinary / report.EVIDENCE_DIR / record_id
                          / report.INCOMPLETE_MARKER).exists())
        self.assertTrue((ordinary / report.SNAPSHOT_DIR / f"{record_id}.spice").is_file())


class TestCapacitorCornerSmoke(InstalledPdkCase):
    """``sim/smoke-cap-corners``: the capacitor-only corners change the MIM
    capacitance.

    The operating point of ``smoke-pdk`` is the same at ``cap_ff``, ``tt`` and
    ``cap_ss``, so that fixture cannot tell whether ``cap_bcs`` / ``cap_typ``
    / ``cap_wcs`` reach the ``cap_cmim`` model. This one measures the
    capacitance itself, so the ordering low, typical, high is the proof, and
    the typical-only control is what shows that ordering can fail.
    """

    FIXTURE = CAP_SMOKE
    #: The capacitor-only corners, lowest MIM capacitance first.
    ORDER = ("cap_ff", "tt", "cap_ss")
    #: Relative spread below which three readings count as one capacitance.
    #: The real corners step by about 10 % each; decks that differ in nothing
    #: agree far more closely than this.
    AGREEMENT_RELTOL = 1e-9

    def _measure(self, corners, label):
        """Simulate one point per corner; every point must succeed."""
        points = self._grid(corners)
        self.workdirs += 1
        results = runner.run_grid(self.tb, self.pdk, points, self.tmp / f"{self.workdirs}-{label}")
        for result in results:
            self.assertEqual(result.status, "ok", f"{result.point.corner_id}: {result.message}")
        return points, results

    @staticmethod
    def _capacitances(results):
        return {result.point.corner.name: result.measurements["c"] for result in results}

    def _assert_ordered(self, values):
        """Three positive capacitances: low at ``cap_ff``, typical at ``tt``,
        high at ``cap_ss``."""
        for corner, value in values.items():
            self.assertGreater(value, 0.0, f"{corner}: capacitance must be positive")
        low, typical, high = (values[corner] for corner in self.ORDER)
        self.assertGreater(typical, low, values)
        self.assertGreater(high, typical, values)

    def _failures(self, points, results):
        """The manifest's own limits, as ``(kind, axis)`` per failure."""
        analysis = report.analyze_results(self.tb, points, results)
        self.assertTrue(analysis["reconciliation"]["complete"])
        return [(failure["kind"], failure.get("axis")) for failure in analysis["failures"]]

    def test_capacitor_corners_order_the_mim_capacitance(self):
        points, results = self._measure(resolve_corners(self.ORDER), "normal")
        self._assert_ordered(self._capacitances(results))
        self.assertEqual(self._failures(points, results), [])

    def test_typical_only_control_agrees_and_fails_the_ordering(self):
        """``corners.sabotage`` keeps the names and forces every section to
        typical: the same deck three times, so one capacitance three times.
        The readings agree, the ordering that passes above fails, and the
        manifest's process-spread limit is the only one that notices."""
        corners = sabotage(resolve_corners(self.ORDER))
        self.assertEqual({corner.sections for corner in corners},
                         {resolve_corners(["tt"])[0].sections})
        points, results = self._measure(corners, "sabotaged")
        values = self._capacitances(results)
        mean = sum(values.values()) / len(values)
        self.assertLessEqual(max(values.values()) - min(values.values()),
                             self.AGREEMENT_RELTOL * abs(mean), values)
        with self.assertRaises(AssertionError):
            self._assert_ordered(values)
        self.assertEqual(self._failures(points, results),
                         [("min_spread_pct_by_axis", "process")])

    def test_cli_run_selftest_and_sabotage(self):
        """The same verdicts through the CLI, on the manifest's own corners: a
        plain run passes and, being disposable, records nothing, ``selftest``
        (the harness's corner-switching control) passes, and ``run
        --sabotage`` fails the process-spread limit. Each case is ``(argv,
        exit code, line in stdout, line in stderr)``."""
        cases = (
            (["run", str(CAP_SMOKE)], 0, "3/3 points ok", ""),
            (["selftest", str(CAP_SMOKE)], 0,
             "ok: corner switching demonstrably changes the simulated result", ""),
            (["run", str(CAP_SMOKE), "--sabotage"], 1, "3/3 points ok",
             "FAIL: c min_spread_pct_by_axis on the process axis="),
        )
        for argv, code, in_stdout, in_stderr in cases:
            with self.subTest(command=" ".join(argv)):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    status = cli.main([*argv, "--workdir", str(self.tmp / "cli")])
                self.assertEqual(status, code, f"{out.getvalue()}\n{err.getvalue()}")
                self.assertIn(in_stdout, out.getvalue())
                if argv[0] == "run":
                    self.assertIn("nothing recorded", out.getvalue())
                if in_stderr:
                    self.assertIn(in_stderr, err.getvalue())


class TestDigitalSmoke(unittest.TestCase):
    def setUp(self):
        reasons = environment.digital_environment()
        if reasons:
            self.skipTest("; ".join(reasons))
        self.tmp = Path(tempfile.mkdtemp(prefix="sar-ctrl-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_cocotb_regression_passes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = environment.load_verification_runner().run(self.tmp)
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("ok: 7 test(s): 0 failed, 0 errored, 0 skipped", out.getvalue())


if __name__ == "__main__":
    unittest.main()
