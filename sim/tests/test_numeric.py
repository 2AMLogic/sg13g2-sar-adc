"""Hermetic unit tests for ``sim/harness/numeric.py`` -- the one definition of
"a finite real number" that the harness's validators and graders share. Pure
stdlib; no PDK, no simulator. Pins down both halves of the rule: a ``bool`` is
never a number (although ``bool`` subclasses ``int``), and ``NaN`` and
``+/-inf`` are never finite.
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from harness.numeric import finite_real, is_real_number  # noqa: E402


class TestIsRealNumber(unittest.TestCase):
    def test_ints_and_floats_are_real_numbers(self):
        for good in (0, 7, -3, 10**18, 0.0, -0.0, 1.5, 1e308):
            with self.subTest(value=good):
                self.assertTrue(is_real_number(good))

    def test_bool_is_not_a_real_number(self):
        """``bool`` subclasses ``int``: ``True`` must never be compared as ``1``."""
        for bad in (True, False):
            with self.subTest(value=bad):
                self.assertTrue(isinstance(bad, int))
                self.assertFalse(is_real_number(bad))

    def test_anything_else_is_not_a_real_number(self):
        for bad in ("1", "", None, 1j, [1], (1.0,), {"min": 1}, object()):
            with self.subTest(value=bad):
                self.assertFalse(is_real_number(bad))


class TestFiniteReal(unittest.TestCase):
    def test_finite_ints_and_floats_are_finite_reals(self):
        for good in (0, 7, -3, 10**18, 0.0, -0.0, 1.5, -1e308, 5e-324):
            with self.subTest(value=good):
                self.assertTrue(finite_real(good))

    def test_nan_and_infinity_are_refused(self):
        """A NaN compares False against every limit, i.e. it would silently pass."""
        for bad in (math.nan, math.inf, -math.inf, float("nan"), float("inf")):
            with self.subTest(value=bad):
                self.assertFalse(finite_real(bad))

    def test_bool_is_refused(self):
        for bad in (True, False):
            with self.subTest(value=bad):
                self.assertFalse(finite_real(bad))

    def test_non_numeric_values_are_refused(self):
        for bad in ("1.0", "", None, 1j, [1.0], (1.0,), {"min": 1.0}, object()):
            with self.subTest(value=bad):
                self.assertFalse(finite_real(bad))

    def test_finite_real_is_the_type_test_plus_finiteness(self):
        """The manifest validator reports a wrong type and a non-finite number
        differently, so the two predicates must agree on what a real number is."""
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                self.assertTrue(is_real_number(value))
                self.assertFalse(finite_real(value))
        for value in (True, "1", None, 1j):
            with self.subTest(value=value):
                self.assertFalse(is_real_number(value))
                self.assertFalse(finite_real(value))


if __name__ == "__main__":
    unittest.main()
