"""Hermetic checks of sim/bootsw-distortion/bench.py (no PDK, no simulator)."""

from __future__ import annotations

import importlib.util
import json
import math
import unittest
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "bootsw-distortion" / "bench.py"
_spec = importlib.util.spec_from_file_location("bootsw_bench", BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)

VDD = 1.2


def fake_corner(distortion: float = 0.0, stress_v: float = 1.0) -> dict:
    """A corner whose samples are a sine per side with a planted cubic term."""
    values = {m["name"]: stress_v for m in bench.measurements()}
    for sw in bench.SWITCHES:
        for fk, tone in bench.FREQS.items():
            for side, sign in (("p", 1), ("n", -1)):
                for k in range(bench.N_RECORD):
                    x = sign * math.sin(2 * math.pi * tone * k / bench.N_RECORD)
                    values[bench.sample_name(sw, fk, side, k)] = VDD * (
                        0.5 + 0.4 * (x + distortion * x**3))
    return {"corner_id": "fake", "supply_v": {"vdd": VDD},
            "measurements": [{"name": n, "value": v} for n, v in values.items()]}


class GeneratedFiles(unittest.TestCase):
    def test_committed_files_match_the_generator(self):
        for name, text in bench.files().items():
            self.assertEqual((BENCH.parent / name).read_text(), text, name)

    def test_grid_is_the_45_point_one(self):
        corners = json.loads(bench.files()["request-pvt.json"])["corners"]
        self.assertEqual(
            len(corners["process"]) * len(corners["temperature_c"])
            * len(corners["supply_v"]["vdd"]), 45)

    def test_every_terminal_pair_is_probed(self):
        self.assertEqual({dev for dev, _ in bench.devices()},
                         {"MS", "M4", "M1", "M2", "M3", "M7", "MIP", "MIN", "M9"})
        names = {m["name"] for m in bench.measurements()}
        for stem in bench.stress_specs():
            self.assertLessEqual({f"{stem}_max", f"{stem}_min"}, names)


class Analysis(unittest.TestCase):
    def test_archived_terminal_map_reproduces_baseline_excesses(self):
        archive = BENCH.parent / "records" / "20261229-222351-e69a7ab"
        report = bench.load_report(archive / "tolerance.json.gz")
        results = bench.analyze_report(report, archive / "bootsw.spice")
        saved = json.loads((archive / "tolerance-results.json").read_text())
        self.assertEqual(results[0]["peaks"], saved["corners"][0]["peaks"])
        self.assertEqual(bench.excesses(results), saved["stress"])
        with self.assertRaises(ValueError):
            bench.analyze_report(report)

    def test_planted_distortion_is_measured(self):
        clean = bench.corner_result(fake_corner(), VDD)["dynamic"]["boot_lo"]
        bent = bench.corner_result(fake_corner(0.01), VDD)["dynamic"]["boot_lo"]
        self.assertGreater(clean["sfdr_db"], 150)
        # x + d*x^3 puts the third harmonic at d/4 over 1 + 3d/4
        self.assertAlmostEqual(bent["sfdr_db"], 20 * math.log10(1.0075 / 0.0025), places=3)

    def test_incomplete_corner_and_failed_report_are_refused(self):
        corner = fake_corner()
        corner["measurements"][0]["value"] = None
        with self.assertRaises(ValueError):
            bench.corner_result(corner, VDD)
        with self.assertRaises(ValueError):
            bench.analyze_report({"status": "error", "corners": []})

    def test_voltage_above_a_limit_is_listed(self):
        within = bench.excesses([bench.corner_result(fake_corner(stress_v=1.4), VDD)])
        self.assertFalse([e for e in within if e["over"]])
        over = bench.excesses([bench.corner_result(fake_corner(stress_v=1.55), VDD)])
        self.assertEqual({e["pair"] for e in over if e["over"]}, {"vds"})


if __name__ == "__main__":
    unittest.main()
