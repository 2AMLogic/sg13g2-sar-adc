"""The harness selections for the populations ``spec/target-spec.md`` grades."""

import types
import unittest

from harness import corners, report


class SpecCornerSelections(unittest.TestCase):
    def check(self, set_name, suffix):
        selected = corners.resolve_corners([set_name])
        grid = corners.build_grid(selected, (-40, 27, 125), [1.08, 1.20, 1.32])
        self.assertEqual(len(grid), 45)
        self.assertEqual(
            [c.sections for c in selected],
            [
                (f"mos_{mos}{suffix}", f"cap_typ{suffix}", f"res_typ{suffix}")
                for mos in ("tt", "ff", "ss", "fs", "sf")
            ],
        )
        self.assertEqual([c.mismatch for c in selected], [bool(suffix)] * 5)

    def test_deterministic_grid_holds_passives_typical(self):
        self.check("spec_pvt", "")

    def test_acquisition_extremes_keep_slow_mos_and_typical_resistors(self):
        selected = corners.resolve_corners(["spec_acquisition"])
        self.assertEqual(
            [c.sections for c in selected],
            [("mos_ss", cap, "res_typ") for cap in ("cap_bcs", "cap_wcs")],
        )

    def test_statistical_rows_use_typical_passive_mismatch(self):
        self.check("spec_mc", "_mismatch")

    def conformance(self, declared, run):
        bench = types.SimpleNamespace(corners=(declared,), nominal_supply_v=1.2)
        grid = corners.build_grid(corners.resolve_corners(run), (-40, 27, 125), [1.08, 1.20, 1.32])
        return report.matrix_conformance(bench, grid)

    def test_one_mos_process_is_not_the_declared_matrix(self):
        # Three corner names, 27 points, every one on mos_ss.
        result = self.conformance("spec_pvt", ["ss_captyp", "ss_capbcs", "ss_capwcs"])
        self.assertFalse(result["full"])
        self.assertIn("mos_tt/cap_typ/res_typ", result["missing"][0])
        self.assertEqual(result["coverage"]["expected"], 45)
        self.assertEqual(result["coverage"]["observed"], 9)

    def test_declared_matrix_is_full_when_run(self):
        for declared in corners.SPEC_MATRIX_SETS:
            with self.subTest(declared=declared):
                result = self.conformance(declared, [declared])
                self.assertTrue(result["full"], result["missing"])
                self.assertEqual(result["coverage"]["observed"], 45)

    def test_mismatch_off_run_does_not_cover_the_statistical_matrix(self):
        self.assertFalse(self.conformance("spec_mc", ["spec_pvt"])["full"])

    def test_bench_supply_does_not_move_the_required_supplies(self):
        for declared in corners.SPEC_MATRIX_SETS:
            with self.subTest(declared=declared):
                bench = types.SimpleNamespace(corners=(declared,), nominal_supply_v=1.1)
                grid = corners.build_grid(corners.resolve_corners([declared]), (-40, 27, 125),
                                          corners.supply_points(1.1))
                result = report.matrix_conformance(bench, grid)
                self.assertFalse(result["full"])
                self.assertEqual(result["coverage"]["observed"], 0)
                self.assertIn("1.08 V, 1.20 V, 1.32 V", result["missing"][0])

    def acquisition(self, run):
        bench = types.SimpleNamespace(corners=("spec_pvt", "spec_acquisition"),
                                      nominal_supply_v=1.2)
        grid = corners.build_grid(corners.resolve_corners(run), (-40, 27, 125), [1.08, 1.20, 1.32])
        return report.matrix_conformance(bench, grid)

    def test_omitting_the_declared_acquisition_extremes_is_a_subset(self):
        result = self.acquisition(["spec_pvt"])
        self.assertFalse(result["full"])
        self.assertEqual(result["coverage"]["expected"], 47)
        self.assertEqual(result["coverage"]["absent"], 2)

    def test_pvt_grid_with_acquisition_extremes_is_full(self):
        result = self.acquisition(["spec_pvt", "spec_acquisition"])
        self.assertTrue(result["full"], result["missing"])
        self.assertEqual(result["coverage"]["observed"], 47)

    def test_acquisition_extremes_alone_are_not_the_matrix(self):
        self.assertFalse(self.conformance("spec_acquisition", ["spec_acquisition"])["full"])


if __name__ == "__main__":
    unittest.main()
