"""Hermetic tests for the seeded Monte Carlo runner: seed and draw-count
bookkeeping, refusals, failed draws and the recording policy. No ngspice and
no PDK -- the CLI runs against a fake PDK install and a simulator double."""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SIM_DIR = TESTS_DIR.parent
for entry in (str(SIM_DIR), str(TESTS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import test_disposable as disposable  # noqa: E402
import test_pdk_wiring as wiring  # noqa: E402
from harness import cli, montecarlo, report, runner, testbench  # noqa: E402
from harness.corners import resolve_corners  # noqa: E402


class TestBookkeeping(unittest.TestCase):
    def test_seed_list(self):
        self.assertEqual(montecarlo.seed_list(5, 3), [5, 6, 7])

    def test_bad_ranges_are_refused(self):
        for first, draws in ((0, 3), (-2, 5), (1, 0), (montecarlo.MAX_SEED, 2)):
            with self.subTest(first=first, draws=draws), self.assertRaises(ValueError):
                montecarlo.seed_list(first, draws)

    def test_corner_rules(self):
        plain, mismatch = resolve_corners(["tt", "tt_mismatch"])
        montecarlo.check_corner(mismatch, False)
        montecarlo.check_corner(plain, True)
        with self.assertRaises(ValueError):
            montecarlo.check_corner(plain, False)
        with self.assertRaises(ValueError):
            montecarlo.check_corner(mismatch, True)

    def test_sample_standard_deviation(self):
        stats = montecarlo.measure_stats([1.0, 2.0, 3.0])
        self.assertEqual((stats["mean"], stats["stdev"], stats["min"], stats["max"]),
                         (2.0, 1.0, 1.0, 3.0))
        self.assertIsNone(montecarlo.measure_stats([1.0])["stdev"])

    def test_control_needs_two_identical_draws(self):
        check = lambda values: montecarlo.control_problems(
            {"v": montecarlo.measure_stats(values)})
        self.assertEqual(check([1.0, 1.0]), [])
        self.assertTrue(check([1.0, 1.0000001]))
        self.assertTrue(check([1.0]))

    def test_a_testbench_setting_its_own_seed_is_refused(self):
        tb = testbench.load(disposable.SMOKE)
        montecarlo.check_seed_ownership(tb)
        for change in ({"analyses": ("setseed 3", "op")}, {"options": ("seed=random",)}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                montecarlo.check_seed_ownership(dataclasses.replace(tb, **change))


class TestCli(disposable.CliRunCase):
    """``cli.main(["mc", ...])`` with a double whose ``vout`` follows the seed."""

    def mc(self, experiment, *flags, failing=(), ignored=(), spread=True):
        seeds: list[int] = []

        def subprocess_run(argv, **kwargs):
            if argv[0] != runner.NGSPICE:
                return SimpleNamespace(stdout="", stderr="", returncode=1)
            deck = Path(argv[-1]).read_text()
            match = re.search(r"  setseed (\d+)\n  reset\n  op\n", deck)
            seed = int(match.group(1))
            seeds.append(seed)
            vout = 0.8 + (0.001 * seed if spread else 0.0)
            text = f"m_vout = {vout!r}\nm_vdd = 1.2\n"
            if seed in ignored:
                text += "Warning: Cannot use 0 as seed!\n"
            return SimpleNamespace(stdout=text, stderr="", returncode=int(seed in failing))

        out, err = io.StringIO(), io.StringIO()
        with wiring.isolated_env(SG13G2_PDK_PATH=str(self.fake.variant)), \
                mock.patch.object(cli, "SIM_DIR", self.fake.sim), \
                mock.patch.object(cli, "ngspice_version",
                                  return_value=disposable.NGSPICE_BANNER), \
                mock.patch.object(runner.subprocess, "run", side_effect=subprocess_run), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["mc", str(experiment), *flags])
        return code, out.getvalue() + err.getvalue(), seeds

    def summaries(self, experiment):
        return [json.loads(p.read_text())
                for p in sorted(experiment.glob("*/*/summary.json"))]

    FLAGS = ("--first-seed", "4", "--draws", "3")

    def test_disposable_population_keeps_every_draw_and_records_nothing(self):
        experiment = self.experiment("disposable", disposable=True)
        code, output, seeds = self.mc(experiment, *self.FLAGS)
        self.assertEqual(code, 0, output)
        self.assertEqual(seeds, [4, 5, 6])
        (summary,) = self.summaries(experiment)
        self.assertEqual((summary["seeds"], summary["draw_count"], summary["complete"]),
                         ([4, 5, 6], 3, True))
        self.assertEqual(summary["statistics_seeds"], [4, 5, 6])
        self.assertAlmostEqual(summary["statistics"]["vout"]["stdev"], 0.001)
        self.assertEqual(len(summary["point"]["corner_sections"]), 3)
        for pattern in ("*/draws/seed-*/*.spice", "*/draws/seed-*/*.log"):
            self.assertEqual(len(list((experiment / "_build").glob(pattern))), 3)
        for name in disposable.EVIDENCE_DIRS:
            self.assertFalse((experiment / name).exists())

    def test_seed_below_one_launches_nothing(self):
        experiment = self.experiment("low", disposable=True)
        code, _, seeds = self.mc(experiment, "--first-seed", "0", "--draws", "3")
        self.assertEqual((code, seeds), (2, []))

    def test_corner_without_mismatch_needs_the_control_mark(self):
        experiment = self.experiment("plain", disposable=True)
        code, output, seeds = self.mc(experiment, *self.FLAGS, "--corner", "tt")
        self.assertEqual((code, seeds), (2, []), output)

    def test_negative_control_passes_only_on_zero_spread(self):
        flags = (*self.FLAGS, "--corner", "tt", "--negative-control")
        experiment = self.experiment("control", disposable=True)
        self.assertEqual(self.mc(experiment, *flags, spread=False)[0], 0)
        code, output, _ = self.mc(experiment, *flags, spread=True)
        self.assertEqual(code, 1)
        self.assertIn("Negative control FAILED", output)

    def test_planted_failures_are_counted_listed_and_incomplete(self):
        for kind in ("failing", "ignored"):
            with self.subTest(kind=kind):
                experiment = self.experiment(kind, disposable=True)
                code, output, _ = self.mc(experiment, *self.FLAGS, **{kind: (5,)})
                self.assertEqual(code, 1)
                self.assertIn("INCOMPLETE", output)
                (summary,) = self.summaries(experiment)
                self.assertEqual((summary["draw_count"], summary["successful_draws"],
                                  summary["complete"]), (3, 2, False))
                self.assertEqual([f["seed"] for f in summary["failures"]], [5])
                self.assertEqual(summary["statistics_seeds"], [4, 6])

    def test_an_ordinary_manifest_records_the_population(self):
        experiment = self.experiment("recorded", disposable=False)
        code, output, _ = self.mc(experiment, *self.FLAGS)
        self.assertEqual(code, 0, output)
        (record,) = (experiment / report.RECORDS_DIR).glob("*.md")
        self.assertIn("**Seeds**: 4, 5, 6", record.read_text())
        bundle = experiment / report.EVIDENCE_DIR / record.stem
        self.assertFalse((bundle / report.INCOMPLETE_MARKER).exists())
        self.assertEqual(len(list(bundle.glob("draws/seed-*/*.log"))), 3)
        self.assertTrue((bundle / "summary.json").is_file())
        (summary,) = self.summaries(experiment)
        self.assertEqual(summary["draws"][0]["log"],
                         f"corners/{record.stem}/draws/seed-4/tt_mismatch_27c_1.20v.log")


if __name__ == "__main__":
    unittest.main()
