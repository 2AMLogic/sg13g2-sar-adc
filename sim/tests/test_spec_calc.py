"""Arithmetic of the DR-0001 sizing script."""

import importlib.util
import unittest
from pathlib import Path
from unittest import mock

CALC = Path(__file__).resolve().parents[2] / "spec" / "dr-0001-support" / "calc.py"


class SizingLineFit(unittest.TestCase):
    def test_constant_shift_has_no_best_fit_inl(self):
        spec = importlib.util.spec_from_file_location("dr0001_calc", CALC)
        calc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(calc)
        shift = [0.5] * (calc.CODES - 1)
        with mock.patch.object(calc, "threshold_errors", return_value=shift):
            stats = calc.mc_linearity("mcs", calc.mcs_nodes(), [1] * 9, 0.001, 2, 1)
        self.assertAlmostEqual(stats["per_sample"]["max_abs_inl"]["mean"], 0.0, places=12)


if __name__ == "__main__":
    unittest.main()
