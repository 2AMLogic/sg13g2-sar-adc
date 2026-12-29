"""Check the four-clock acquisition budget in DR-0001."""

import importlib.util
import math
import unittest
from pathlib import Path

CALC = Path(__file__).resolve().parents[2] / "spec" / "dr-0001-support" / "calc.py"
spec = importlib.util.spec_from_file_location("dr_0001_calc", CALC)
calc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calc)


class AcquisitionBudget(unittest.TestCase):
    def test_full_scale_residual_at_the_load_limit_is_half_an_lsb(self):
        for rate, slot in ((10e6, 25e-9), (25e6, 10e-9)):
            for path_ohm in (300, 400):
                with self.subTest(rate=rate, path_ohm=path_ohm):
                    load_f = calc.max_acquisition_load_f(rate, path_ohm)
                    residual_lsb = 1024 * math.exp(-slot / (path_ohm * load_f))
                    self.assertAlmostEqual(residual_lsb, 0.5)

    def test_unit_enlargement_and_parasitics_spend_the_same_margin(self):
        limit = calc.max_acquisition_load_f(10e6, 400)
        nominal = 512 * calc.cap_ff(3.0) * 1e-15
        enlarged = 512 * calc.cap_ff(3.5) * 1e-15
        self.assertLess(nominal, limit)
        self.assertGreater(enlarged, limit)
        self.assertGreater(nominal + 1.1e-12, limit)
        self.assertGreater(nominal, calc.max_acquisition_load_f(25e6, 400))
