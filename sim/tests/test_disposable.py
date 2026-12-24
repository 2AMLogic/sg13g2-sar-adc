"""Hermetic tests for the ``disposable`` manifest declaration: a testbench
that says it is not evidence is never recorded, whatever the command line
asks for.

``sim/smoke-pdk`` proves the harness-to-PDK wiring and nothing about the
ADC, so its manifest declares ``"disposable": true`` and ``run`` must keep
it out of the append-only evidence tree -- also when the caller passes
``--subset-reason``, which for an ordinary manifest is exactly what turns a
one-corner run into a record. The capacitor-corner smoke
``sim/smoke-cap-corners`` is the same kind of fixture and carries the same
declaration.

Everything here drives the real CLI (``cli.main``) against a temporary copy
of the committed fixture, a fake PDK install and a simulator test double --
no real PDK, no ngspice. The double stands in for ``ngspice -b`` only, so
the numbers say nothing about the circuit; what is under test is which
output mode the CLI selects.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SIM_DIR = TESTS_DIR.parent
for entry in (str(SIM_DIR), str(TESTS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import test_pdk_wiring as wiring  # noqa: E402  (FakeInstall, isolated_env)
from harness import cli, report, runner, testbench  # noqa: E402

SMOKE = SIM_DIR / "smoke-pdk"
CAP_SMOKE = SIM_DIR / "smoke-cap-corners"
NGSPICE_BANNER = "ngspice-47 : Circuit level simulation program"
#: The fixture's two measurements with the device conducting: every check passes.
CONDUCTING = "\nNo. of Data Rows : 1\nm_vout = 8.541152e-01\nm_vdd = 1.200000e+00\n"
#: ``out`` left at the supply -- what a dropped device looks like; ``vout`` fails its maximum.
DROPPED = "\nNo. of Data Rows : 1\nm_vout = 1.200000e+00\nm_vdd = 1.200000e+00\n"
REASON = "harness bring-up"
#: Everything a recorded run adds under ``sim/<experiment-slug>/``.
EVIDENCE_DIRS = (report.RECORDS_DIR, report.EVIDENCE_DIR, report.SNAPSHOT_DIR)


class CliRunCase(unittest.TestCase):
    """``cli.main(["run", ...])`` against a temporary experiment, a fake PDK
    install and a simulator double. Holds no tests of its own."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="recording-policy-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.fake = wiring.FakeInstall(self.tmp / "pdk")

    def experiment(self, name: str, *, disposable: bool) -> Path:
        """A copy of the committed smoke testbench as ``<tmp>/<name>/``.

        ``disposable=True`` keeps the manifest exactly as committed;
        ``disposable=False`` drops the declaration, which leaves an ordinary
        manifest with the same fragment and the same one-point grid.
        """
        experiment = self.tmp / name
        shutil.copytree(SMOKE / testbench.TESTBENCH_DIRNAME,
                        experiment / testbench.TESTBENCH_DIRNAME)
        if not disposable:
            path = experiment / testbench.TESTBENCH_DIRNAME / testbench.MANIFEST_NAME
            manifest = json.loads(path.read_text())
            manifest.pop("disposable", None)
            path.write_text(json.dumps(manifest, indent=2) + "\n")
        return experiment

    def run_cli(self, experiment: Path, *flags: str, output: str = CONDUCTING,
                returncode: int = 0):
        """``(exit code, stdout, stderr, simulator launches)`` of one ``run``.

        ``cli.SIM_DIR`` points at the fake install's ``sim/`` (its own
        ``pdk.json``, no pins), so nothing depends on this machine's PDK,
        ngspice or toolchain pins, and nothing can land in the repository.
        The double answers ``ngspice -b <deck>`` with ``output``; any other
        subprocess (the record's ``git`` provenance) gets an empty reply,
        which the harness reports as an unknown commit.
        """
        launches: list[list[str]] = []

        def subprocess_run(argv, **kwargs):
            if argv[0] != runner.NGSPICE:
                return SimpleNamespace(stdout="", stderr="", returncode=1)
            launches.append(list(argv))
            return SimpleNamespace(stdout=output, stderr="", returncode=returncode)

        out, err = io.StringIO(), io.StringIO()
        with wiring.isolated_env(SG13G2_PDK_PATH=str(self.fake.variant)), \
                mock.patch.object(cli, "SIM_DIR", self.fake.sim), \
                mock.patch.object(cli, "ngspice_version", return_value=NGSPICE_BANNER), \
                mock.patch.object(runner.subprocess, "run", side_effect=subprocess_run), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["run", str(experiment), *flags])
        return code, out.getvalue(), err.getvalue(), launches

    @staticmethod
    def entries(experiment: Path) -> set[str]:
        """Top-level names under the experiment directory."""
        return {path.name for path in experiment.iterdir()}

    def assert_no_evidence(self, experiment: Path):
        for name in EVIDENCE_DIRS:
            self.assertFalse((experiment / name).exists(),
                             f"{name}/ was created under {experiment.name}")


class TestDisposableManifest(unittest.TestCase):
    """The declaration itself: where it is set and how it is validated."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="manifest-flag-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _load(self, **fields) -> testbench.Testbench:
        experiment = self.tmp / "experiment"
        directory = experiment / testbench.TESTBENCH_DIRNAME
        directory.mkdir(parents=True, exist_ok=True)
        manifest = {"name": "x", "netlist": "x.spice", "measure": {"vout": "v(out)"},
                    "checks": {"vout": {"min": 0.0}}, **fields}
        (directory / testbench.MANIFEST_NAME).write_text(json.dumps(manifest))
        (directory / "x.spice").write_text("V1 out 0 1\nR1 out 0 1\n")
        return testbench.load(experiment)

    def test_the_committed_smoke_fixtures_declare_themselves_disposable(self):
        for fixture in (SMOKE, CAP_SMOKE):
            with self.subTest(fixture=fixture.name):
                self.assertIs(testbench.load(fixture).disposable, True)

    def test_recording_is_the_default(self):
        self.assertIs(self._load().disposable, False)
        self.assertIs(self._load(disposable=False).disposable, False)
        self.assertIs(self._load(disposable=True).disposable, True)
        self.assertIs(wiring.wiring_testbench(self.tmp).disposable, False)

    def test_a_value_that_is_not_a_boolean_is_refused_at_load(self):
        """``"false"`` and ``0`` are truthy/falsy by accident, not by
        declaration; neither may decide whether a run becomes evidence."""
        for value in ("true", "false", 1, 0, None, [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError) as caught:
                self._load(disposable=value)
            self.assertIn("'disposable' must be true or false", str(caught.exception))
            self.assertIn(testbench.MANIFEST_NAME, str(caught.exception))


class TestDisposableRun(CliRunCase):
    """A disposable manifest takes the scratch-only path, flags or not."""

    def test_run_records_nothing_with_or_without_a_subset_reason(self):
        cases = (
            ("bare", ()),
            ("reasoned", ("--subset-reason", REASON)),
            ("all-flags", ("--subset-reason", REASON, "--claim", "wiring works",
                                      "--supersedes", "20260101-000000-abc1234")),
        )
        for name, flags in cases:
            with self.subTest(flags=flags):
                experiment = self.experiment(name, disposable=True)
                before = self.entries(experiment)
                code, out, err, launches = self.run_cli(experiment, *flags)
                self.assertEqual(code, 0, f"{out}\n{err}")
                self.assertEqual(len(launches), 1)
                self.assert_no_evidence(experiment)
                # The scratch workspace is the only thing the run adds ...
                self.assertEqual(self.entries(experiment) - before, {"_build"})
                # ... and the run says where it is and that nothing was recorded.
                scratch = [line for line in out.splitlines()
                           if line.startswith("scratch workspace: ")]
                self.assertEqual(len(scratch), 1, out)
                workspace = Path(scratch[0].split(": ", 1)[1])
                self.assertEqual(workspace.parent, experiment / "_build")
                self.assertTrue((workspace / "tt_27c_1.20v.log").is_file())
                self.assertIn(f"decks and logs: {workspace}", out)
                self.assertIn("1/1 points ok", out)
                self.assertIn("nothing recorded", out)
                self.assertIn("disposable", out)
                self.assertNotIn("wrote ", out)

    def test_recording_flags_given_to_a_disposable_manifest_are_called_out(self):
        experiment = self.experiment("called-out", disposable=True)
        _, _, err, _ = self.run_cli(experiment, "--subset-reason", REASON)
        self.assertIn("--subset-reason", err)
        self.assertIn("disposable", err)
        self.assertIn(testbench.MANIFEST_NAME, err)
        # Nothing to call out when no recording flag was passed.
        quiet = self.experiment("quiet", disposable=True)
        _, _, err, _ = self.run_cli(quiet)
        self.assertEqual(err, "")

    def test_exit_status_is_still_the_simulator_and_check_verdict(self):
        """(name, what the double returns, expected stdout, expected stderr)"""
        cases = (
            # The device was dropped: every point simulates, the vout limit fails.
            ("check-failure", {"output": DROPPED}, "1/1 points ok", "FAIL: vout"),
            # ngspice itself failed: no point succeeded, so no limit is judged.
            ("simulator-failure", {"output": "Error: no such vector\n", "returncode": 1},
             "0/1 points ok", ""),
        )
        for name, double, in_stdout, in_stderr in cases:
            for flags in ((), ("--subset-reason", REASON)):
                with self.subTest(case=name, flags=flags):
                    experiment = self.experiment(f"{name}-{len(flags)}", disposable=True)
                    code, out, err, launches = self.run_cli(experiment, *flags, **double)
                    self.assertEqual(code, 1, f"{out}\n{err}")
                    self.assertEqual(len(launches), 1)
                    self.assertIn(in_stdout, out)
                    self.assertIn(in_stderr, err)
                    self.assertIn("nothing recorded", out)
                    self.assert_no_evidence(experiment)

    def test_no_write_and_sabotage_keep_working_on_a_disposable_manifest(self):
        for flag in ("--no-write", "--sabotage"):
            with self.subTest(flag=flag):
                experiment = self.experiment(f"flagged-{flag.strip('-').replace('-', '')}", disposable=True)
                code, out, err, _ = self.run_cli(experiment, flag)
                self.assertEqual(code, 0, f"{out}\n{err}")
                self.assertIn("nothing recorded", out)
                self.assert_no_evidence(experiment)


class TestOrdinaryManifestStillRecords(CliRunCase):
    """Positive control: the same fragment and the same one-point grid,
    without the declaration, is recorded exactly as before."""

    def test_a_justified_subset_is_recorded(self):
        experiment = self.experiment("ordinary", disposable=False)
        code, out, err, launches = self.run_cli(experiment, "--subset-reason", REASON)
        self.assertEqual(code, 0, f"{out}\n{err}")
        self.assertEqual(len(launches), 1)

        records = sorted((experiment / report.RECORDS_DIR).glob("*.md"))
        self.assertEqual(len(records), 1, out)
        record_id = records[0].stem
        text = records[0].read_text()
        self.assertIn(f"Justification: {REASON}", text)
        self.assertIn("Subset of the mandated PVT matrix", text)
        self.assertIn(f"wrote {records[0]}", out)
        self.assertNotIn("nothing recorded", out)

        bundles = sorted((experiment / report.EVIDENCE_DIR).iterdir())
        self.assertEqual([bundle.name for bundle in bundles], [record_id])
        self.assertFalse((bundles[0] / report.INCOMPLETE_MARKER).exists())
        for name in ("tt_27c_1.20v.log", "tt_27c_1.20v.spice"):
            self.assertTrue((bundles[0] / name).is_file(), name)
        self.assertEqual(sorted(p.name for p in (experiment / report.SNAPSHOT_DIR).iterdir()),
                         [f"{record_id}.spice"])

    def test_an_unjustified_subset_is_still_refused(self):
        experiment = self.experiment("unjustified", disposable=False)
        before = self.entries(experiment)
        code, out, err, launches = self.run_cli(experiment)
        self.assertEqual(code, 2, f"{out}\n{err}")
        self.assertEqual(launches, [])
        self.assertIn("--subset-reason", err)
        self.assertEqual(self.entries(experiment), before)

    def test_no_write_still_records_nothing(self):
        experiment = self.experiment("explored", disposable=False)
        code, out, err, _ = self.run_cli(experiment, "--no-write")
        self.assertEqual(code, 0, f"{out}\n{err}")
        self.assertIn("--no-write", out)
        self.assertIn("nothing recorded", out)
        self.assertNotIn("disposable", out)
        self.assert_no_evidence(experiment)


if __name__ == "__main__":
    unittest.main()
