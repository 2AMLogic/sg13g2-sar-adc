"""Hermetic checks for sim/comparator-reuse (no PDK, no simulator)."""

from __future__ import annotations

import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "comparator_reuse_bench", ROOT / "sim" / "comparator-reuse" / "bench.py")
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


class ReuseLock(unittest.TestCase):
    def setUp(self):
        self.lock = json.loads(bench.LOCK.read_text())

    def test_vendored_files_match_the_lock(self):
        self.assertEqual(bench.verify_lock(ROOT, self.lock), [])

    def test_a_changed_file_fails_the_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            for imp in self.lock["imports"]:
                for f in imp["files"]:
                    dst = Path(tmp) / f["local"]
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes((ROOT / f["local"]).read_bytes())
            self.assertEqual(bench.verify_lock(Path(tmp), self.lock), [])
            first = self.lock["imports"][0]["files"][0]["local"]
            (Path(tmp) / first).write_text("tampered\n")
            self.assertEqual(bench.verify_lock(Path(tmp), self.lock),
                             [f"{first}: sha256 differs"])

    def test_generated_files_are_current(self):
        for name, (net, req) in bench.benches().items():
            with self.subTest(name=name):
                base = ROOT / "sim" / "comparator-reuse"
                self.assertEqual((base / req["netlist"]).read_text(), net)
                committed = base / f"request-{name.replace('_', '-')}.json"
                self.assertEqual(json.loads(committed.read_text()), req)


class Analysis(unittest.TestCase):
    def test_probit_fit_recovers_a_known_sigma_and_trip(self):
        levels = bench.LEVELS_MV
        fracs = [bench.phi((x - 0.3) / 1.2) for x in levels]
        sigma, mu = bench.fit_probit(levels, fracs, 1000)
        self.assertTrue(math.isclose(sigma, 1.2, abs_tol=0.01))
        self.assertTrue(math.isclose(mu, 0.3, abs_tol=0.01))

    def _ladder_values(self, trip_mv: float) -> dict:
        v = {}
        for i, level in enumerate(bench.LADDER_MV):
            positive = level > trip_mv
            v.update({f"preup_{i}": -1.0, f"endup_{i}": 1.0 if positive else -1.0,
                      f"predn_{i}": 1.0, f"enddn_{i}": 1.0 if positive else -1.0,
                      f"tup_{i}": 1e-9 + i * 1e-12, f"tdn_{i}": 2e-9 + i * 1e-12})
        return v

    def test_ladder_brackets_the_trip_and_picks_levels_a_tenth_away(self):
        trip = (bench.LADDER_MV[10] + bench.LADDER_MV[11]) / 2
        row = bench.ladder_row(self._ladder_values(trip), bench.LADDER_MV)
        self.assertAlmostEqual(row["trip_mv"], trip, places=3)
        self.assertAlmostEqual(row["td_pos_ns"], 1.013)
        self.assertAlmostEqual(row["td_neg_ns"], 2.008)
        for i in (13, 8):
            self.assertAlmostEqual(abs(bench.LADDER_MV[i] - trip), 0.1, places=6)

    def test_ladder_without_decisions_is_non_resolving(self):
        row = bench.ladder_row(self._ladder_values(99.0), bench.LADDER_MV)
        self.assertFalse(row["resolved"])
        self.assertIsNone(row["trip_mv"])

    def test_merging_keeps_run_points_over_lost_ones(self):
        def point(temp, value):
            diags = [] if value is not None else [{"code": "lost_shard"}]
            return {"process": "mos_tt", "temperature_c": temp,
                    "supply_v": {"vdd": 1.2}, "diagnostics": diags,
                    "measurements": [{"name": "m", "value": value}]}
        old = {"corners": [point(-40, 1.0), point(27, None), point(125, None)]}
        new = {"corners": [point(-40, None), point(27, 2.0)]}
        merged = bench.merge([old, new])
        self.assertEqual(bench.values(merged), {
            "tt_-40c_1.20v": {"m": 1.0}, "tt_27c_1.20v": {"m": 2.0}})
        self.assertEqual(bench.not_run(merged), ["tt_125c_1.20v"])
        self.assertIsNone(bench.merge([]))


if __name__ == "__main__":
    unittest.main()
