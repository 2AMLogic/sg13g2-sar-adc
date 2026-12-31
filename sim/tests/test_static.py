"""Hermetic unit tests for ``sim/harness/static.py`` -- the DNL / INL graders.
Pure math over synthetic transition characteristics and histograms; no PDK,
no simulator, no numpy.

Pins down the IEEE 1241-style definitions and their negative controls:

1. An ideal converter reads exactly zero DNL and INL on both the ramp and
   the histogram path, and has no missing code.
2. Planted defects read what theory says: a zero-width code is DNL = -1 and
   is reported missing; a negative width is non-monotonic (DNL < -1); a
   stuck bit removes every code that has that bit set; gain and offset are
   removed by both reference lines; a bow reads smaller against the
   best-fit line than against the endpoint line.
3. Limits come from config: the same measurement passes or fails purely by
   the limit it is graded against.
   A strict bound (``<``) is its own operator, ``exclusive_max``: a ramp
   whose peak sits exactly on the bound fails it and passes the inclusive
   ``max``.
4. Malformed characteristics are refused (wrong length, non-finite, a
   non-increasing ramp, a bad ``line``), never reported as a number.
"""

from __future__ import annotations

import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from harness import grade  # noqa: E402
from harness import static as st  # noqa: E402

N_BITS = 10
CODES = 1 << N_BITS
#: Test limits -- fixtures for :func:`st.grade`, not specification values.
IDEAL_LIMITS = {"dnl_abs_max": {"max": 0.75}, "inl_abs_max": {"max": 1.0},
                "missing_code_count": {"max": 0}}

#: The same fixture bounds as strict inequalities, with the zero missing-code
#: limit left inclusive. Still fixtures, not specification values.
STRICT_LIMITS = {"dnl_abs_max": {"exclusive_max": 0.75}, "inl_abs_max": {"exclusive_max": 1.0},
                 "missing_code_count": {"max": 0}}


def ramp_inputs(hits_per_code=64, offset=0.007):
    """A linear ramp over the whole range with exactly ``hits_per_code`` hits
    per code (the first code's hits are truncated by the start of the ramp)."""
    return [i / hits_per_code + offset for i in range(CODES * hits_per_code)]


def via_histogram(levels):
    """The density path: ramp capture of a converter with ``levels``."""
    codes = st.quantize(ramp_inputs(), levels, N_BITS)
    return st.analyze_histogram(st.histogram_from_codes(codes, N_BITS), N_BITS)


class TestIdealConverter(unittest.TestCase):
    def test_ideal_ramp_reads_zero_on_both_lines(self):
        for line in st.LINES:
            with self.subTest(line=line):
                result = st.analyze_ramp(st.ideal_ramp(N_BITS), N_BITS, line)
                self.assertEqual(result["dnl_lsb"], [None, *([0.0] * (CODES - 2)), None])
                self.assertEqual(result["inl_lsb"], [None, *([0.0] * (CODES - 1))])
                self.assertEqual(result["lsb"], 1.0)
                for name in ("dnl_max", "dnl_min", "inl_max", "inl_min", "dnl_abs_max",
                             "inl_abs_max", "missing_code_count"):
                    self.assertEqual(result[name], 0, name)
                self.assertEqual(result["missing_codes"], [])
                self.assertFalse(result["non_monotonic"])
                self.assertEqual(st.grade(result, IDEAL_LIMITS), [])

    def test_histogram_path_agrees_with_the_ramp_path(self):
        result = via_histogram(st.ideal_ramp(N_BITS))
        for name in ("dnl_max", "dnl_min", "inl_max", "inl_min"):
            self.assertLess(abs(result[name]), 1e-9, name)
        self.assertAlmostEqual(result["lsb"] * CODES, 1.0, places=9)   # in ramp-span units
        self.assertEqual(result["missing_code_count"], 0)

    def test_end_codes_have_no_dnl_and_code_zero_has_no_inl(self):
        result = st.analyze_ramp(st.ideal_ramp(N_BITS), N_BITS)
        self.assertIsNone(result["dnl_lsb"][0])
        self.assertIsNone(result["dnl_lsb"][CODES - 1])
        self.assertIsNone(result["inl_lsb"][0])
        self.assertEqual(len(result["dnl_lsb"]), CODES)
        self.assertEqual(len(result["inl_lsb"]), CODES)

    def test_units_follow_the_input(self):
        volts = [k * 1.2e-3 for k in range(1, CODES)]
        result = st.analyze_ramp(volts, N_BITS)
        self.assertAlmostEqual(result["lsb"], 1.2e-3, places=12)
        self.assertAlmostEqual(result["dnl_abs_max"], 0.0, places=9)

    def test_fixture_quantizer_is_ideal(self):
        levels = st.ideal_ramp(4)
        self.assertEqual(st.quantize([0.0, 0.5, 1.0, 1.5, 14.9, 15.0, 40.0], levels, 4),
                         [0, 0, 1, 1, 14, 15, 15])


class TestInputRange(unittest.TestCase):
    """Every code needs positive width within the allowed input range."""

    FULL = (0.0, float(CODES))  # ideal transitions sit at k = 1 .. M-1 LSB

    def check(self, shift, expected):
        levels = [t + shift for t in st.ideal_ramp(N_BITS)]
        for line in st.LINES:
            with self.subTest(shift=shift, line=line):
                result = st.analyze_ramp(levels, N_BITS, line, input_range=self.FULL)
                if result["unobserved_transitions"]:
                    self.assertIsNone(result["dnl_abs_max"])
                    self.assertIsNone(result["inl_abs_max"])
                else:
                    self.assertAlmostEqual(result["dnl_abs_max"], 0.0, places=9)
                    self.assertAlmostEqual(result["inl_abs_max"], 0.0, places=9)
                self.assertEqual(result["missing_codes"], expected)
                self.assertEqual(result["missing_code_count"], len(expected))
                self.assertFalse(result["non_monotonic"])
                self.assertEqual(st.analyze_ramp(levels, N_BITS, line)["missing_codes"], [])
        histogram = via_histogram(levels)
        self.assertEqual(histogram["missing_codes"], expected)
        self.assertEqual(histogram["missing_code_count"], len(expected))

    def test_ideal_reaches_both_rails(self):
        self.check(0.0, [])

    def test_shift_of_one_lsb_loses_a_rail_code(self):
        self.check(-1.0, [0])
        self.check(1.0, [CODES - 1])

    def test_shift_of_two_lsb_loses_a_rail_and_an_interior_code(self):
        self.check(-2.0, [0, 1])
        self.check(2.0, [CODES - 2, CODES - 1])

    def test_partial_overlap_keeps_a_code_reachable(self):
        self.check(-1.5, [0])
        self.check(1.5, [CODES - 1])

    def test_repeated_and_reversed_transitions_are_still_detected(self):
        for width in (0.0, -0.5):
            levels = [t - 2.0 for t in st.ideal_ramp(N_BITS)]
            levels[500] = levels[499] + width
            with self.subTest(width=width):
                result = st.analyze_ramp(levels, N_BITS, input_range=self.FULL)
                self.assertEqual(result["missing_codes"], [0, 1, 500])
                self.assertEqual(result["missing_code_count"], 3)
                self.assertEqual(result["non_monotonic"], width < 0)
                self.assertEqual(result["unobserved_transitions"], [1, 2])
                self.assertIsNone(result["inl_abs_max"])

    def test_unobservable_crossing_has_no_inl_wherever_it_lies(self):
        # T[1] at or below the lower rail: every observable code is the same.
        levels = [float(k - 1) for k in range(1, CODES)]
        for first in (-0.25, -3.0, 0.0, float("-inf")):
            levels[0] = first
            with self.subTest(first=first):
                result = st.analyze_ramp(levels, N_BITS, "best_fit", input_range=self.FULL)
                self.assertEqual(result["unobserved_transitions"], [1])
                self.assertEqual(result["missing_codes"], [0])
                self.assertIsNone(result["inl_abs_max"])
                failed = {f["metric"] for f in st.grade(result, IDEAL_LIMITS)}
                self.assertEqual(failed, {"dnl_abs_max", "inl_abs_max", "missing_code_count"})

    def test_infinite_level_needs_an_input_range(self):
        levels = st.ideal_ramp(N_BITS)
        levels[-1] = float("inf")
        with self.assertRaises(ValueError):
            st.analyze_ramp(levels, N_BITS)

    def test_bad_input_range_is_refused(self):
        with self.assertRaises(ValueError):
            st.analyze_ramp(st.ideal_ramp(N_BITS), N_BITS, input_range=(1.0, 1.0))


class TestPlantedDefects(unittest.TestCase):
    def _levels(self):
        return st.ideal_ramp(N_BITS)

    def test_missing_code_is_dnl_minus_one_and_is_reported(self):
        levels = self._levels()
        levels[500] = levels[499]            # T[501] == T[500]: code 500 has zero width
        for label, result in (("ramp", st.analyze_ramp(levels, N_BITS)),
                              ("histogram", via_histogram(levels))):
            with self.subTest(path=label):
                # Code 500 has zero width; it merges with its neighbour, which
                # becomes two LSB wide. DNL is -1 and +1, |DNL| is 1 LSB.
                self.assertAlmostEqual(result["dnl_lsb"][500], -1.0)
                self.assertAlmostEqual(result["dnl_lsb"][499], 0.0)
                self.assertAlmostEqual(result["dnl_lsb"][501], 1.0)
                self.assertAlmostEqual(result["dnl_min"], -1.0)
                self.assertAlmostEqual(result["dnl_max"], 1.0)
                self.assertAlmostEqual(result["dnl_abs_max"], 1.0)
                self.assertEqual(result["missing_codes"], [500])
                self.assertEqual(result["missing_code_count"], 1)
                self.assertFalse(result["non_monotonic"])
                # INL shows the 1 LSB notch at the transition that moved.
                self.assertAlmostEqual(result["inl_lsb"][500], 0.0)
                self.assertAlmostEqual(result["inl_lsb"][501], -1.0)
                self.assertAlmostEqual(result["inl_lsb"][502], 0.0)
                self.assertAlmostEqual(result["inl_min"], -1.0)
                self.assertEqual(st.grade(result, IDEAL_LIMITS), [
                    {"metric": "dnl_abs_max", "kind": "max", "limit": 0.75, "value": 1.0},
                    {"metric": "missing_code_count", "kind": "max", "limit": 0, "value": 1},
                ])

    def test_histogram_reports_a_missing_rail_code(self):
        """A rail bin with no hits is a missing code, alone or together; the
        transition-only path has no width for an end code and cannot see it."""
        for label, counts, expected in (
            ("bottom", [0, 128, 128, 128], [0]),
            ("top", [128, 128, 128, 0], [3]),
            ("both", [0, 128, 128, 0], [0, 3]),
            ("interior", [128, 0, 128, 128], [1]),
        ):
            with self.subTest(rail=label):
                result = st.analyze_histogram(counts, 2)
                self.assertEqual(result["missing_codes"], expected)
                self.assertEqual(result["missing_code_count"], len(expected))
                failures = st.grade(result, {"missing_code_count": {"max": 0}})
                self.assertEqual([f["metric"] for f in failures], ["missing_code_count"])

    def test_histogram_without_missing_codes_still_passes(self):
        result = st.analyze_histogram([128] * 4, 2)
        self.assertEqual(result["missing_codes"], [])
        self.assertEqual(st.grade(result, {"missing_code_count": {"max": 0}}), [])

    def test_negative_width_is_non_monotonic(self):
        levels = self._levels()
        levels[500] = levels[499] - 0.5
        result = st.analyze_ramp(levels, N_BITS)
        self.assertAlmostEqual(result["dnl_lsb"][500], -1.5)
        self.assertTrue(result["non_monotonic"])
        self.assertEqual(result["missing_codes"], [500])

    def test_wide_and_narrow_codes_read_their_width(self):
        levels = self._levels()
        levels[500] += 0.5                       # code 500 is half an LSB wider...
        levels[501] += 0.5                       # ...and its neighbour is unchanged
        result = st.analyze_ramp(levels, N_BITS)
        self.assertAlmostEqual(result["dnl_lsb"][500], 0.5, delta=0.01)
        self.assertAlmostEqual(result["dnl_lsb"][501], 0.0, delta=0.01)
        self.assertAlmostEqual(result["dnl_lsb"][499], 0.0, delta=0.01)
        self.assertEqual(result["dnl_max"], result["dnl_lsb"][500])
        self.assertEqual(result["dnl_abs_max"], result["dnl_max"])
        failures = st.grade(result, {"dnl_max": {"max": 0.1}})
        self.assertEqual(len(failures), 1)
        self.assertEqual((failures[0]["metric"], failures[0]["kind"]), ("dnl_max", "max"))
        self.assertAlmostEqual(failures[0]["value"], 0.5, delta=0.01)

    def test_gain_and_offset_errors_are_removed_by_both_lines(self):
        for line in st.LINES:
            gain, offset = 1.04, 0.37
            result = st.analyze_ramp([gain * k + offset for k in range(1, CODES)], N_BITS, line)
            with self.subTest(line=line):
                self.assertAlmostEqual(result["lsb"], gain, places=9)
                self.assertAlmostEqual(result["dnl_abs_max"], 0.0, places=9)
                self.assertAlmostEqual(result["inl_abs_max"], 0.0, places=9)

    def test_bow_reads_smaller_against_the_best_fit_line(self):
        levels = [k + 4.0 * (k / 1023) * (1 - k / 1023) for k in range(1, CODES)]
        endpoint = st.analyze_ramp(levels, N_BITS, "endpoint")
        best_fit = st.analyze_ramp(levels, N_BITS, "best_fit")
        # Endpoint line: both ends read 0, the bow's 1 LSB peak shows in full.
        self.assertAlmostEqual(endpoint["inl_max"], 0.998, delta=0.01)
        self.assertAlmostEqual(endpoint["inl_min"], 0.0, delta=1e-9)
        self.assertAlmostEqual(endpoint["inl_abs_max"], 0.998, delta=0.01)
        # Best-fit line: it cuts through the bow, so the figure is both
        # smaller and two-sided (+1/3 LSB at the peak, -2/3 LSB at the ends).
        self.assertAlmostEqual(best_fit["inl_max"], 0.333, delta=0.01)
        self.assertAlmostEqual(best_fit["inl_min"], -0.665, delta=0.01)
        self.assertAlmostEqual(best_fit["inl_abs_max"], 0.665, delta=0.01)
        self.assertLess(best_fit["inl_abs_max"], endpoint["inl_abs_max"])
        for result in (endpoint, best_fit):
            self.assertAlmostEqual(result["dnl_abs_max"], 0.0, delta=0.01)
            self.assertEqual(result["missing_code_count"], 0)
        # A record must say which line it used: the same converter fails an
        # 0.7 LSB limit against one reference and passes it against the other.
        self.assertNotEqual(endpoint["line"], best_fit["line"])
        self.assertEqual(st.grade(endpoint, {"inl_abs_max": {"max": 0.7}})[0]["value"],
                         endpoint["inl_abs_max"])
        self.assertEqual(st.grade(best_fit, {"inl_abs_max": {"max": 0.7}}), [])

    def test_stuck_bit_removes_every_code_that_has_it(self):
        bit = 3
        levels = [1.0]
        for k in range(2, CODES):
            previous_code = k - 1
            levels.append(levels[-1] + (0.0 if previous_code & (1 << bit) else 1.0))
        expected = [c for c in range(1, CODES - 1) if c & (1 << bit)]
        self.assertEqual(len(expected), 511)
        result = st.analyze_ramp(levels, N_BITS)
        self.assertEqual(result["missing_codes"], expected)
        self.assertEqual(result["missing_code_count"], len(expected))
        self.assertTrue(all(result["dnl_lsb"][c] == -1.0 for c in expected))
        codes = st.quantize(ramp_inputs(), levels, N_BITS)
        # Only the top code (which has the bit) survives: it is the open
        # interval above the last transition level, not a zero-width one.
        survivors = {code for code in codes if code & (1 << bit)}
        self.assertEqual(survivors, {CODES - 1})
        self.assertEqual(via_histogram(levels)["missing_codes"], expected)
        failures = st.grade(result, IDEAL_LIMITS)
        # DNL at -1, a missing-code count, and an INL that sawtooths by the
        # width the merged codes absorb: every linearity limit fails.
        self.assertEqual({f["metric"] for f in failures},
                         {"dnl_abs_max", "inl_abs_max", "missing_code_count"})
        self.assertGreater(result["inl_abs_max"], 1.0)
        self.assertLess(result["inl_abs_max"], 16.0)

    def test_seeded_random_mismatch_gives_a_finite_nonzero_spread(self):
        rng = random.Random(10)
        error, levels = 0.0, []
        for k in range(1, CODES):
            error += rng.gauss(0, 0.15)
            levels.append(k + error)
        result = st.analyze_ramp(levels, N_BITS)
        self.assertTrue(math.isfinite(result["dnl_abs_max"]) and result["dnl_abs_max"] > 0)
        self.assertTrue(math.isfinite(result["inl_abs_max"]) and result["inl_abs_max"] > 0)
        self.assertEqual(result["dnl_abs_max"],
                         max(abs(v) for v in result["dnl_lsb"] if v is not None))
        self.assertEqual(result["inl_abs_max"],
                         max(abs(v) for v in result["inl_lsb"] if v is not None))
        self.assertEqual(result["missing_code_count"], 0)
        # Config decides: the same measurement passes above its value and
        # fails below it.
        self.assertEqual(st.grade(result, {"dnl_abs_max": {"max": result["dnl_abs_max"] + 1e-9}}), [])
        self.assertEqual(len(st.grade(result, {"dnl_abs_max": {"max": result["dnl_abs_max"] - 1e-9}})), 1)


class TestStrictUpperBounds(unittest.TestCase):
    """A ramp whose peak |DNL| or |INL| equals a bound exactly: every shift is
    a dyadic fraction of an LSB on the ideal ramp, so the endpoint LSB stays
    exactly 1.0 and the figures are exact -- equality here is real equality,
    not a rounding accident."""

    @staticmethod
    def _from_json(limits: dict) -> dict:
        """``limits`` as a grader reads it from a limits file."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "limits.json"
            path.write_text(json.dumps(limits))
            return grade.load_limits(path, st.METRICS)

    @staticmethod
    def _shifted(shifts: dict) -> dict:
        """The ideal ramp with ``shifts`` (transition ``k`` -> LSB) applied."""
        levels = st.ideal_ramp(N_BITS)
        for k, shift in shifts.items():
            levels[k - 1] += shift
        return st.analyze_ramp(levels, N_BITS)

    def _one_shifted_transition(self, shift=0.75):
        return self._shifted({501: shift})

    def _three_shifted_transitions(self):
        return self._shifted({500: 0.5, 501: 1.0, 502: 0.5})

    def test_the_ramps_land_exactly_on_one_bound_each(self):
        one = self._one_shifted_transition()
        self.assertEqual((one["dnl_abs_max"], one["inl_abs_max"], one["missing_code_count"]),
                         (0.75, 0.75, 0))
        three = self._three_shifted_transitions()
        self.assertEqual((three["dnl_abs_max"], three["inl_abs_max"], three["missing_code_count"]),
                         (0.5, 1.0, 0))
        for result in (one, three):
            self.assertEqual(result["lsb"], 1.0)
            self.assertFalse(result["non_monotonic"])

    def test_a_dnl_peak_on_its_strict_bound_fails_that_metric_alone(self):
        limits = self._from_json(STRICT_LIMITS)
        self.assertEqual(limits, STRICT_LIMITS)
        self.assertEqual(st.grade(self._one_shifted_transition(), limits), [
            {"metric": "dnl_abs_max", "kind": "exclusive_max", "limit": 0.75, "value": 0.75},
        ])

    def test_an_inl_peak_on_its_strict_bound_fails_that_metric_alone(self):
        limits = self._from_json(STRICT_LIMITS)
        self.assertEqual(st.grade(self._three_shifted_transitions(), limits), [
            {"metric": "inl_abs_max", "kind": "exclusive_max", "limit": 1.0, "value": 1.0},
        ])

    def test_the_same_ramps_pass_the_inclusive_maximum(self):
        """``max`` keeps its inclusive meaning; the operator is the only difference."""
        limits = self._from_json(IDEAL_LIMITS)
        for label, result in (("one", self._one_shifted_transition()),
                              ("three", self._three_shifted_transitions())):
            with self.subTest(ramp=label):
                self.assertEqual(st.grade(result, limits), [])

    def test_just_below_the_strict_bound_passes_and_just_above_fails(self):
        limits = self._from_json(STRICT_LIMITS)
        step = 2.0**-30                      # exact on a 10-bit ramp in LSB
        below = self._one_shifted_transition(0.75 - step)
        self.assertEqual(below["dnl_abs_max"], 0.75 - step)
        self.assertEqual(st.grade(below, limits), [])
        above = self._one_shifted_transition(0.75 + step)
        self.assertEqual(st.grade(above, limits), [
            {"metric": "dnl_abs_max", "kind": "exclusive_max", "limit": 0.75,
             "value": 0.75 + step},
        ])
        # The inclusive maximum agrees away from the bound.
        inclusive = self._from_json(IDEAL_LIMITS)
        self.assertEqual(st.grade(below, inclusive), [])
        self.assertEqual([(f["metric"], f["kind"]) for f in st.grade(above, inclusive)],
                         [("dnl_abs_max", "max")])

    def test_zero_missing_codes_stays_an_inclusive_maximum(self):
        limits = self._from_json({"missing_code_count": {"max": 0}})
        self.assertEqual(st.grade(st.analyze_ramp(st.ideal_ramp(N_BITS), N_BITS), limits), [])
        levels = st.ideal_ramp(N_BITS)
        levels[500] = levels[499]
        self.assertEqual(st.grade(st.analyze_ramp(levels, N_BITS), limits), [
            {"metric": "missing_code_count", "kind": "max", "limit": 0, "value": 1},
        ])

    def test_the_best_fit_line_is_graded_by_the_same_operator(self):
        """The operator belongs to the limit, not to a reference line."""
        levels = st.ideal_ramp(N_BITS)
        levels[500] += 0.75
        result = st.analyze_ramp(levels, N_BITS, "best_fit")
        peak = result["dnl_abs_max"]
        self.assertEqual(st.grade(result, {"dnl_abs_max": {"max": peak}}), [])
        self.assertEqual(st.grade(result, {"dnl_abs_max": {"exclusive_max": peak}}), [
            {"metric": "dnl_abs_max", "kind": "exclusive_max", "limit": peak, "value": peak},
        ])


class TestReferenceLines(unittest.TestCase):
    def test_endpoint_inl_is_zero_at_both_ends_for_any_monotonic_converter(self):
        rng = random.Random(3)
        error, levels = 0.0, []
        for k in range(1, CODES):
            error += rng.gauss(0, 0.2)
            levels.append(k + error)
        result = st.analyze_ramp(levels, N_BITS, "endpoint")
        self.assertAlmostEqual(result["inl_lsb"][1], 0.0, places=12)
        self.assertAlmostEqual(result["inl_lsb"][CODES - 1], 0.0, places=12)
        self.assertAlmostEqual(result["lsb"], (levels[-1] - levels[0]) / (CODES - 2), places=12)

    def test_best_fit_inl_has_zero_mean_and_is_the_least_squares_line(self):
        levels = [k + 3.0 * (k / 1023) * (1 - k / 1023) + 0.2 * math.sin(k / 50)
                  for k in range(1, CODES)]
        result = st.analyze_ramp(levels, N_BITS, "best_fit")
        self.assertAlmostEqual(sum(result["inl_lsb"][1:]), 0.0, places=9)
        # The residual of the fit is orthogonal to the k axis as well.
        self.assertAlmostEqual(sum(k * result["inl_lsb"][k] for k in range(1, CODES)), 0.0, places=6)
        residual = sum((result["inl_lsb"][k]) ** 2 for k in range(1, CODES))
        endpoint = st.analyze_ramp(levels, N_BITS, "endpoint")
        endpoint_residual = sum((endpoint["inl_lsb"][k]) ** 2 for k in range(1, CODES))
        self.assertLessEqual(residual, endpoint_residual + 1e-6)

    def test_small_converters(self):
        for n_bits in (2, 3, 4, 6):
            with self.subTest(n_bits=n_bits):
                result = st.analyze_ramp(st.ideal_ramp(n_bits), n_bits)
                self.assertEqual(len(result["dnl_lsb"]), 2**n_bits)
                self.assertEqual(result["dnl_abs_max"], 0.0)
                self.assertEqual(st.code_count(n_bits), 2**n_bits)


class TestValidation(unittest.TestCase):
    def test_wrong_number_of_levels_is_refused(self):
        for levels in ([], [1.0], st.ideal_ramp(N_BITS)[:-1], st.ideal_ramp(N_BITS) + [2000.0]):
            with self.subTest(length=len(levels)), self.assertRaises(ValueError):
                st.analyze_ramp(levels, N_BITS)

    def test_non_finite_level_is_refused(self):
        for bad in (math.nan, math.inf, None, True, "1"):
            levels = st.ideal_ramp(N_BITS)
            levels[7] = bad
            with self.subTest(level=bad), self.assertRaises(ValueError):
                st.analyze_ramp(levels, N_BITS)

    def test_bad_n_bits_is_refused(self):
        for bad in (1, 0, True, 10.0, st.MAX_N_BITS + 1):
            with self.subTest(n_bits=bad), self.assertRaises(ValueError):
                st.analyze_ramp(st.ideal_ramp(N_BITS), bad)

    def test_bad_line_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            st.analyze_ramp(st.ideal_ramp(N_BITS), N_BITS, "endpoints")
        self.assertIn("endpoints", str(caught.exception))

    def test_non_increasing_ramp_is_refused(self):
        levels = st.ideal_ramp(N_BITS)
        levels.reverse()
        with self.assertRaises(ValueError) as caught:
            st.analyze_ramp(levels, N_BITS)
        self.assertIn("do not increase", str(caught.exception))

    def test_transitions_must_be_a_sequence(self):
        for bad in (None, 5.0, "1,2,3"):
            with self.subTest(levels=bad), self.assertRaises(ValueError):
                st.analyze_ramp(bad, N_BITS)

    def test_histogram_shape_is_checked(self):
        with self.assertRaises(ValueError):
            st.analyze_histogram([10] * (CODES - 1), N_BITS)
        with self.assertRaises(ValueError):
            st.analyze_histogram([10] * CODES, N_BITS, "nope")
        counts = [10] * CODES
        counts[3] = -1
        with self.assertRaises(ValueError) as caught:
            st.analyze_histogram(counts, N_BITS)
        self.assertIn("negative", str(caught.exception))
        counts[3] = math.nan
        with self.assertRaises(ValueError):
            st.analyze_histogram(counts, N_BITS)

    def test_empty_histogram_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            st.analyze_histogram([0] * CODES, N_BITS)
        self.assertIn("empty", str(caught.exception))

    def test_histogram_from_codes_rejects_non_codes(self):
        for bad in (1024, -1, 1.5, True, None):
            with self.subTest(code=bad), self.assertRaises(ValueError):
                st.histogram_from_codes([0, 1, bad], N_BITS)

    def test_transitions_from_histogram_normalises_to_the_total(self):
        levels = st.transitions_from_histogram([10, 20, 30, 40], 2)
        self.assertEqual(levels, [0.1, 0.3, 0.6])

    def test_grade_refuses_a_limit_on_a_derived_field(self):
        result = st.analyze_ramp(st.ideal_ramp(N_BITS), N_BITS)
        with self.assertRaises(grade.LimitsError):
            st.grade(result, {"dnl_lsb": {"max": 1.0}})


if __name__ == "__main__":
    unittest.main()
