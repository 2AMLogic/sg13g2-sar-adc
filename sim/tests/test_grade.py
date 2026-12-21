"""Hermetic unit tests for ``sim/harness/grade.py`` -- the config-driven
limits check the DNL/INL and FFT graders share. Pure stdlib; no PDK, no
simulator. Pins down that a limit is never silently skipped: an unknown
metric, an unknown key, an empty or malformed limit and a non-finite value
are all refused or failed, never read as a pass. Also pins down which
comparisons include their bound: ``min`` / ``max`` / ``max_abs`` pass at
equality, ``exclusive_max`` fails there.
"""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from harness import grade  # noqa: E402

METRICS = ("a", "b")


class TestValidateLimits(unittest.TestCase):
    def test_valid_limits_pass_through_as_a_copy(self):
        limits = {"a": {"min": 0, "max_abs": 1.5}, "b": {"max": 2.0}}
        out = grade.validate_limits(limits, METRICS)
        self.assertEqual(out, {"a": {"min": 0, "max_abs": 1.5}, "b": {"max": 2.0}})
        self.assertIsNot(out["a"], limits["a"])

    def test_unknown_metric_is_refused(self):
        with self.assertRaises(grade.LimitsError) as caught:
            grade.validate_limits({"c": {"min": 1}}, METRICS)
        self.assertIn("'c'", str(caught.exception))
        self.assertIn("not measured", str(caught.exception))

    def test_unknown_limit_key_is_refused(self):
        with self.assertRaises(grade.LimitsError) as caught:
            grade.validate_limits({"a": {"minimum": 1}}, METRICS)
        self.assertIn("minimum", str(caught.exception))

    def test_empty_limit_object_is_refused(self):
        with self.assertRaises(grade.LimitsError):
            grade.validate_limits({"a": {}}, METRICS)

    def test_empty_limits_are_refused(self):
        with self.assertRaises(grade.LimitsError) as caught:
            grade.validate_limits({}, METRICS)
        self.assertIn("verifies nothing", str(caught.exception))

    def test_non_object_limit_is_refused(self):
        for bad in (1, "min", [1], None):
            with self.subTest(limit=bad), self.assertRaises(grade.LimitsError):
                grade.validate_limits({"a": bad}, METRICS)

    def test_non_mapping_is_refused(self):
        for bad in ([], "a", None, 3):
            with self.subTest(limits=bad), self.assertRaises(grade.LimitsError):
                grade.validate_limits(bad, METRICS)

    def test_non_finite_and_non_numeric_limits_are_refused(self):
        for bad in (math.nan, math.inf, -math.inf, True, "1.0", None):
            with self.subTest(limit=bad), self.assertRaises(grade.LimitsError) as caught:
                grade.validate_limits({"a": {"min": bad}}, METRICS)
            self.assertIn("finite number", str(caught.exception))

    def test_negative_max_abs_is_refused(self):
        with self.assertRaises(grade.LimitsError):
            grade.validate_limits({"a": {"max_abs": -0.1}}, METRICS)

    def test_exclusive_max_is_a_limit_key(self):
        self.assertIn("exclusive_max", grade.LIMIT_KEYS)
        limits = {"a": {"exclusive_max": 0.75}, "b": {"min": 0, "exclusive_max": 2}}
        out = grade.validate_limits(limits, METRICS)
        self.assertEqual(out, limits)
        self.assertIsNot(out["a"], limits["a"])

    def test_exclusive_max_must_be_a_finite_number(self):
        for bad in (math.nan, math.inf, -math.inf, True, "0.75", None):
            with self.subTest(limit=bad), self.assertRaises(grade.LimitsError) as caught:
                grade.validate_limits({"a": {"exclusive_max": bad}}, METRICS)
            self.assertIn("['a']['exclusive_max']", str(caught.exception))
            self.assertIn("finite number", str(caught.exception))

    def test_misspelt_exclusive_max_is_refused_and_the_error_names_the_key(self):
        """A near miss must not fall back to no check at all."""
        for typo in ("exclusiveMaximum", "max_exclusive", "exclusive-max", "lt"):
            with self.subTest(key=typo), self.assertRaises(grade.LimitsError) as caught:
                grade.validate_limits({"a": {typo: 0.75}}, METRICS)
            self.assertIn(typo, str(caught.exception))
            self.assertIn("exclusive_max", str(caught.exception))

    def test_error_names_the_source(self):
        with self.assertRaises(grade.LimitsError) as caught:
            grade.validate_limits({"a": {}}, METRICS, source="spec/limits.json")
        self.assertTrue(str(caught.exception).startswith("spec/limits.json['a']: "), str(caught.exception))


class TestLoadLimits(unittest.TestCase):
    def _load(self, text: str) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "limits.json"
            path.write_text(text)
            return grade.load_limits(path, METRICS)

    def test_loads_a_file(self):
        self.assertEqual(self._load('{"a": {"min": 1.0}}'), {"a": {"min": 1.0}})

    def test_loads_an_exclusive_max(self):
        loaded = self._load('{"a": {"exclusive_max": 0.75}, "b": {"max": 0}}')
        self.assertEqual(loaded, {"a": {"exclusive_max": 0.75}, "b": {"max": 0}})
        # The loaded operator is the one that grades: equality fails it.
        failures = grade.grade({"a": 0.75, "b": 0}, loaded)
        self.assertEqual(failures, [{"metric": "a", "kind": "exclusive_max", "limit": 0.75,
                                     "value": 0.75}])

    def test_duplicate_key_is_refused(self):
        with self.assertRaises(grade.LimitsError) as caught:
            self._load('{"a": {"min": 1.0, "min": 2.0}}')
        self.assertIn("limits.json", str(caught.exception))

    def test_duplicate_exclusive_max_is_refused(self):
        with self.assertRaises(grade.LimitsError) as caught:
            self._load('{"a": {"exclusive_max": 1.0, "exclusive_max": 2.0}}')
        self.assertIn("limits.json", str(caught.exception))

    def test_invalid_json_is_refused(self):
        with self.assertRaises(grade.LimitsError) as caught:
            self._load('{"a": ')
        self.assertIn("limits.json", str(caught.exception))

    def test_missing_file_is_an_oserror(self):
        with self.assertRaises(OSError):
            grade.load_limits(Path(tempfile.gettempdir()) / "no-such-limits-3.json", METRICS)


class TestGrade(unittest.TestCase):
    def test_passing_metrics_give_no_failures(self):
        limits = {"a": {"min": 0.0, "max": 2.0, "max_abs": 5.0}, "b": {"max": -10.0}}
        self.assertEqual(grade.grade({"a": 1.0, "b": -20.0}, limits), [])
        self.assertTrue(grade.passed([]))

    def test_min_and_max_violations_are_named(self):
        limits = {"a": {"min": 0.0, "max": 2.0}}
        failures = grade.grade({"a": 3.0}, limits)
        self.assertEqual(failures, [{"metric": "a", "kind": "max", "limit": 2.0, "value": 3.0}])
        failures = grade.grade({"a": -1.0}, limits)
        self.assertEqual(failures, [{"metric": "a", "kind": "min", "limit": 0.0, "value": -1.0}])
        self.assertFalse(grade.passed(failures))

    def test_bounds_are_inclusive(self):
        for value in (0.0, 2.0):
            with self.subTest(value=value):
                self.assertEqual(grade.grade({"a": value}, {"a": {"min": 0.0, "max": 2.0}}), [])
        self.assertEqual(grade.grade({"a": -1.0}, {"a": {"max_abs": 1.0}}), [])

    def test_inclusive_max_still_passes_at_the_bound(self):
        """``max`` keeps its meaning: equal to the bound is a pass, a zero
        bound included (the form "no missing codes" takes)."""
        self.assertEqual(grade.grade({"a": 0.75}, {"a": {"max": 0.75}}), [])
        for zero in (0, 0.0):
            with self.subTest(value=zero):
                self.assertEqual(grade.grade({"a": zero}, {"a": {"max": 0}}), [])
        self.assertEqual(grade.grade({"a": 1}, {"a": {"max": 0}}),
                         [{"metric": "a", "kind": "max", "limit": 0, "value": 1}])

    def test_exclusive_max_fails_at_the_bound(self):
        self.assertEqual(grade.grade({"a": 0.75}, {"a": {"exclusive_max": 0.75}}),
                         [{"metric": "a", "kind": "exclusive_max", "limit": 0.75, "value": 0.75}])
        # An integer measurement against an integer bound, and a zero bound.
        self.assertEqual(grade.grade({"a": 2}, {"a": {"exclusive_max": 2}}),
                         [{"metric": "a", "kind": "exclusive_max", "limit": 2, "value": 2}])
        self.assertEqual(grade.grade({"a": 0}, {"a": {"exclusive_max": 0}})[0]["kind"],
                         "exclusive_max")

    def test_exclusive_max_passes_just_below_and_fails_just_above(self):
        for bound in (0.75, 1.0, -3.5, 0.0):
            below = math.nextafter(bound, -math.inf)
            above = math.nextafter(bound, math.inf)
            limits = {"a": {"exclusive_max": bound}}
            with self.subTest(bound=bound):
                self.assertEqual(grade.grade({"a": below}, limits), [])
                self.assertEqual(grade.grade({"a": above}, limits),
                                 [{"metric": "a", "kind": "exclusive_max", "limit": bound,
                                   "value": above}])
                # The inclusive operator differs at the bound and nowhere else.
                inclusive = {"a": {"max": bound}}
                self.assertEqual(grade.grade({"a": below}, inclusive), [])
                self.assertEqual(grade.grade({"a": bound}, inclusive), [])
                self.assertEqual(len(grade.grade({"a": bound}, limits)), 1)
                self.assertEqual(grade.grade({"a": above}, inclusive)[0]["kind"], "max")

    def test_exclusive_max_is_signed_not_a_magnitude(self):
        self.assertEqual(grade.grade({"a": -5.0}, {"a": {"exclusive_max": 0.75}}), [])

    def test_exclusive_max_combines_with_the_other_limits(self):
        limits = {"a": {"min": 0.0, "max": 2.0, "exclusive_max": 2.0, "max_abs": 5.0}}
        self.assertEqual(grade.grade({"a": 1.0}, limits), [])
        # At 2.0 only the strict bound is violated; above it, both maxima are.
        self.assertEqual([f["kind"] for f in grade.grade({"a": 2.0}, limits)], ["exclusive_max"])
        self.assertEqual([f["kind"] for f in grade.grade({"a": 3.0}, limits)],
                         ["max", "exclusive_max"])
        self.assertEqual([f["kind"] for f in grade.grade({"a": -1.0}, limits)], ["min"])

    def test_non_finite_value_fails_an_exclusive_max(self):
        for bad in (math.nan, math.inf, -math.inf, None, True):
            with self.subTest(value=bad):
                failures = grade.grade({"a": bad}, {"a": {"exclusive_max": 1e9}})
                self.assertEqual([f["kind"] for f in failures], ["nonfinite"])
                self.assertEqual(failures[0]["limit"], {"exclusive_max": 1e9})

    def test_max_abs_catches_both_signs(self):
        for value in (0.75, -0.75):
            with self.subTest(value=value):
                self.assertEqual(grade.grade({"a": value}, {"a": {"max_abs": 0.75}}), [])
                failures = grade.grade({"a": value * 1.01}, {"a": {"max_abs": 0.75}})
                self.assertEqual(failures[0]["kind"], "max_abs")
                self.assertEqual(failures[0]["value"], value * 1.01)

    def test_non_finite_value_fails_every_limit(self):
        for bad in (math.nan, math.inf, -math.inf, None):
            with self.subTest(value=bad):
                failures = grade.grade({"a": bad}, {"a": {"min": -1e9, "max": 1e9}})
                self.assertEqual(len(failures), 1)
                self.assertEqual(failures[0]["kind"], "nonfinite")
                observed = failures[0]["value"]
                if isinstance(bad, float) and math.isnan(bad):
                    self.assertTrue(math.isnan(observed))
                else:
                    self.assertIs(observed, bad)

    def test_bool_value_is_not_a_number(self):
        failures = grade.grade({"a": True}, {"a": {"min": 0.0}})
        self.assertEqual(failures[0]["kind"], "nonfinite")

    def test_limit_on_an_unmeasured_metric_is_refused(self):
        with self.assertRaises(grade.LimitsError):
            grade.grade({"a": 1.0}, {"b": {"min": 0.0}})

    def test_a_known_metric_that_was_not_measured_fails_rather_than_passes(self):
        """``known`` only widens validation; an absent measurement is no pass."""
        failures = grade.grade({"a": 1.0}, {"b": {"max": 5.0}}, known=("a", "b"))
        self.assertEqual(failures, [{"metric": "b", "kind": "nonfinite", "limit": {"max": 5.0},
                                     "value": None}])

    def test_limits_decide_not_code(self):
        """The same measurement passes or fails purely by the configured limit."""
        measured = {"enob_bit": 9.1}
        self.assertEqual(grade.grade(measured, {"enob_bit": {"min": 9.0}}), [])
        self.assertEqual(len(grade.grade(measured, {"enob_bit": {"min": 9.5}})), 1)


if __name__ == "__main__":
    unittest.main()
