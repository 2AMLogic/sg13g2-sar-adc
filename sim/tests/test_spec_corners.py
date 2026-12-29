"""The harness selections for the populations ``spec/target-spec.md`` grades."""

import unittest

from harness import corners


class SpecCornerSelections(unittest.TestCase):
    def check(self, set_name, suffix):
        selected = [corners.CORNERS[n] for n in corners.CORNER_SETS[set_name]]
        grid = corners.build_grid(selected, (-40, 27, 125), [1.08, 1.20, 1.32])
        self.assertEqual(len(grid), 45)
        self.assertEqual(
            [c.sections[:2] for c in selected],
            [
                (f"mos_{mos}{suffix}", f"cap_typ{suffix}")
                for mos in ("tt", "ff", "ss", "fs", "sf")
            ],
        )
        self.assertEqual([c.mismatch for c in selected], [bool(suffix)] * 5)

    def test_deterministic_grid_holds_capacitors_typical(self):
        self.check("spec_pvt", "")

    def test_statistical_rows_use_typical_capacitor_mismatch(self):
        self.check("spec_mc", "_mismatch")


if __name__ == "__main__":
    unittest.main()
