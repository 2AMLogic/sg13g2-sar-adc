"""Hermetic unit tests for ``sim/harness/dynamic.py`` -- the coherent-FFT
grader. Pure math over synthetic code streams; no PDK, no simulator, no
numpy (the harness is standard-library only, like the rest of ``sim/``).

What is pinned here, because a long transient is the wrong place to find it
out (mirrors ``2AMLogic/sky130-sar-adc``'s ``test_dynamic_enob_fft.py``):

1. The FFT is a correct DFT (against a direct O(N^2) sum) and the power
   spectrum obeys Parseval, so SNDR is a ratio of true powers.
2. The windowless coherent case: a pure on-bin sine has all its power in one
   bin, DC is excluded, and amplitude is recovered.
3. Known answers: a second on-bin tone (SNDR exact in closed form), planted
   harmonics (THD exact), an ideal 10-bit quantizer on a long record (SNDR ->
   61.96 dB, the textbook 6.02*N + 1.76, and every code present), and an
   ideal quantizer plus seeded noise of known sigma.
4. Planted failures -- a stuck bit, clipping, a planted spur -- each move the
   figure that should catch it and fail limits the ideal stream meets. And
   the converse that matters: a *single* missing code is invisible to a
   4096-point FFT record, which is why missing codes are left to the
   code-density grader (``sim/harness/static.py``).
5. Nothing is silently dropped: a missing, non-finite or out-of-range code
   and an invalid coherent plan are refused.
"""

from __future__ import annotations

import cmath
import math
import random
import sys
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from harness import dynamic as dyn  # noqa: E402
from harness import grade  # noqa: E402
from harness import static as st  # noqa: E402

N_BITS = 10
TOP = 2**N_BITS - 1
#: A long coherent record the ideal-quantizer checks use.
N, BIN = 4096, 311
#: Test limits -- fixtures for :func:`dyn.grade`, not specification values.
IDEAL_LIMITS = {"enob_bit": {"min": 9.5}, "sfdr_db": {"min": 70.0}, "thd_db": {"max": -70.0}}


def ideal_stream(n=N, tone_bin=BIN, amplitude_fraction=0.99):
    return dyn.ideal_quantized_sine(n, tone_bin, amplitude_fraction, N_BITS)


def _naive_dft(x):
    n = len(x)
    return [sum(x[i] * cmath.exp(-2j * math.pi * k * i / n) for i in range(n)) for k in range(n)]


class TestFft(unittest.TestCase):
    def test_matches_direct_dft(self):
        rng = random.Random(61)
        for n in (8, 16, 64):
            x = [rng.uniform(-1, 1) for _ in range(n)]
            fast = dyn.fft(x)
            slow = _naive_dft(x)
            for a, b in zip(fast, slow):
                self.assertAlmostEqual(a.real, b.real, places=9)
                self.assertAlmostEqual(a.imag, b.imag, places=9)

    def test_parseval(self):
        rng = random.Random(29)
        x = [rng.gauss(0, 1) for _ in range(128)]
        mean_square = sum(v * v for v in x) / len(x)
        self.assertAlmostEqual(sum(dyn.power_spectrum(x)), mean_square, places=9)

    def test_rejects_non_power_of_two(self):
        for length in (12, 0, 7, 15):
            with self.subTest(length=length), self.assertRaises(ValueError):
                dyn.fft([0.0] * length)

    def test_is_power_of_two(self):
        self.assertTrue(dyn.is_power_of_two(8))
        for bad in (0, 12, 8.0, True):
            with self.subTest(value=bad):
                self.assertFalse(dyn.is_power_of_two(bad))


class TestCoherentPlan(unittest.TestCase):
    def test_valid_plans(self):
        for n, k in ((32, 7), (64, 13), (1024, 127), (8, 3)):
            dyn.check_coherent(n, k)

    def test_invalid_plans(self):
        for n, k in ((30, 7), (4, 1), (32, 0), (32, 16), (32, 17), (32, 6), (64, 12),
                     (64, 13.0), (64, True), (64, "13")):
            with self.subTest(n=n, k=k), self.assertRaises(ValueError):
                dyn.check_coherent(n, k)


class TestFixtures(unittest.TestCase):
    def test_sine_samples(self):
        samples = dyn.sine_samples(64, 13, 100.0, 0.0, 512.0)
        self.assertEqual(samples[0], 512.0)
        self.assertAlmostEqual(max(samples), 612.0, places=6)
        self.assertAlmostEqual(min(samples), 412.0, places=6)

    def test_ideal_quantize_rounds_half_up_and_clamps(self):
        self.assertEqual(dyn.ideal_quantize(3.49, N_BITS), 3)
        self.assertEqual(dyn.ideal_quantize(3.5, N_BITS), 4)
        self.assertEqual(dyn.ideal_quantize(-4.0, N_BITS), 0)
        self.assertEqual(dyn.ideal_quantize(5000.0, N_BITS), TOP)

    def test_ideal_quantized_sine_stays_in_range_about_mid_scale(self):
        codes = ideal_stream()
        self.assertEqual(len(codes), N)
        self.assertTrue(all(isinstance(c, int) and 0 <= c <= TOP for c in codes))
        self.assertGreater(min(codes), 0)
        self.assertLess(max(codes), TOP)


class TestWindowlessCoherentSine(unittest.TestCase):
    N, BIN, AMP, OFFSET = 64, 13, 100.0, 512.0

    def test_all_power_in_tone_bin_and_dc_excluded(self):
        x = dyn.sine_samples(self.N, self.BIN, self.AMP, 0.7, self.OFFSET)
        spec = dyn.power_spectrum(x)
        self.assertAlmostEqual(spec[self.BIN], self.AMP**2 / 2, places=6)
        self.assertAlmostEqual(spec[0], self.OFFSET**2, places=6)
        leak = sum(p for k, p in enumerate(spec) if k not in (0, self.BIN))
        self.assertLess(leak, 1e-15 * spec[self.BIN])
        result = dyn.analyze(x, self.BIN, n_bits=N_BITS)
        self.assertEqual(result["peak_bin"], self.BIN)
        self.assertNotEqual(result["spur_bin"], self.BIN)
        self.assertTrue(0 < result["spur_bin"] <= self.N // 2)
        self.assertAlmostEqual(result["amplitude_codes"], self.AMP, places=6)
        self.assertAlmostEqual(result["dc_codes"], self.OFFSET, places=6)
        self.assertGreater(result["sndr_db"], 200.0)
        self.assertGreater(result["sfdr_db"], 200.0)
        self.assertLess(result["thd_db"], -200.0)

    def test_offset_is_excluded_from_signal_and_noise(self):
        centred = dyn.analyze(dyn.sine_samples(self.N, self.BIN, self.AMP, 0.0, 512.0),
                              self.BIN, n_bits=N_BITS)
        shifted = dyn.analyze(dyn.sine_samples(self.N, self.BIN, self.AMP, 0.0, 300.0),
                              self.BIN, n_bits=N_BITS)
        # A noise-free record's SNDR is round-off (hundreds of dB) either way;
        # what must carry over exactly is the recovered tone amplitude.
        for result in (centred, shifted):
            self.assertGreater(result["sndr_db"], 200.0)
            self.assertAlmostEqual(result["amplitude_codes"], self.AMP, places=6)
        self.assertAlmostEqual(centred["dc_codes"], 512.0, places=6)
        self.assertAlmostEqual(shifted["dc_codes"], 300.0, places=6)

    def test_amplitude_normalised_to_full_scale(self):
        result = dyn.analyze(ideal_stream(), BIN, N_BITS)
        self.assertEqual(result["full_scale_amplitude_codes"], 512.0)
        self.assertAlmostEqual(result["amplitude_dbfs"], 20 * math.log10(0.99), places=2)
        self.assertAlmostEqual(
            result["sndr_fs_db"], result["sndr_db"] - result["amplitude_dbfs"], places=9
        )
        self.assertAlmostEqual(result["enob_fs_bit"], dyn.enob_from_sndr(result["sndr_fs_db"]))


class TestKnownAnswers(unittest.TestCase):
    """Closed-form records: N = 256, tone on bin 13, so orders 2..9 (bins 26
    .. 117) sit below Nyquist and order 10 (bin 130) folds to bin 126."""

    N, BIN = 256, 13

    @classmethod
    def _tone(cls, amplitude, phase, offset=0.0):
        return dyn.sine_samples(cls.N, cls.BIN, amplitude, phase, offset)

    def test_sndr_and_sfdr_from_a_second_tone(self):
        a1, a2 = 400.0, 0.4
        x = [512 + s + d for s, d in zip(
            self._tone(a1, 0.2), dyn.sine_samples(self.N, 5, a2, 1.1),
        )]
        result = dyn.analyze(x, self.BIN, n_bits=N_BITS)
        self.assertAlmostEqual(result["sndr_db"], 60.0, places=6)
        self.assertAlmostEqual(result["sfdr_db"], 60.0, places=6)
        self.assertEqual(result["spur_bin"], 5)
        self.assertAlmostEqual(dyn.enob_from_sndr(60.0), (60.0 - 1.76) / 6.02, places=12)
        self.assertAlmostEqual(dyn.sndr_from_enob(dyn.enob_from_sndr(60.0)), 60.0, places=12)

    def test_thd_from_a_planted_harmonic(self):
        a1, a3 = 400.0, 0.4
        x = [512 + s + h for s, h in zip(
            self._tone(a1, 0.2), dyn.sine_samples(self.N, 3 * self.BIN, a3, 0.9),
        )]
        result = dyn.analyze(x, self.BIN, n_bits=N_BITS)
        self.assertEqual(result["harmonic_bins"], [26, 39, 52, 65, 78, 91, 104, 117, 126])
        self.assertAlmostEqual(result["thd_db"], 20 * math.log10(a3 / a1), places=6)
        self.assertAlmostEqual(result["sndr_db"], 60.0, places=6)
        self.assertAlmostEqual(result["sfdr_db"], 60.0, places=6)

    def test_thd_sums_the_harmonic_powers(self):
        a1 = 400.0
        x = [512 + s + h2 + h3 for s, h2, h3 in zip(
            self._tone(a1, 0.2),
            dyn.sine_samples(self.N, 2 * self.BIN, 0.4, 0.3),
            dyn.sine_samples(self.N, 3 * self.BIN, 0.4, 1.0),
        )]
        result = dyn.analyze(x, self.BIN, n_bits=N_BITS)
        self.assertAlmostEqual(result["thd_db"], 10 * math.log10((0.4**2 + 0.4**2) / a1**2), places=6)
        only_two = dyn.analyze(x, self.BIN, n_bits=N_BITS, n_harmonics=1)
        self.assertAlmostEqual(only_two["thd_db"], 20 * math.log10(0.4 / a1), places=6)

    def test_harmonic_bins_fold_above_nyquist_and_stop_at_n_harmonics(self):
        self.assertEqual(dyn.harmonic_bins(13, 256), [26, 39, 52, 65, 78, 91, 104, 117, 126])
        self.assertEqual(dyn.harmonic_bins(13, 256, n_harmonics=2), [26, 39])
        self.assertEqual(dyn.harmonic_bins(13, 256, n_harmonics=0), [])
        self.assertEqual(dyn.harmonic_bins(13, 512), [26, 39, 52, 65, 78, 91, 104, 117, 130])
        # Aliased orders land at h*tone mod N, mirrored about N/2.
        self.assertEqual(dyn.harmonic_bins(13, 64), [26, 25, 12, 1, 14, 27, 24, 11, 2])
        self.assertEqual(dyn.harmonic_bins(17, 64, n_harmonics=2), [30, 13])
        self.assertEqual(dyn.harmonic_bins(201, 1024, n_harmonics=2), [402, 421])

    def test_harmonic_bins_count_each_bin_once_and_skip_dc_and_tone(self):
        bins = dyn.harmonic_bins(13, 64)
        self.assertEqual(len(bins), len(set(bins)))
        for n, tone in ((64, 13), (64, 17), (256, 13), (1024, 201), (8, 3)):
            with self.subTest(n=n, tone=tone):
                found = dyn.harmonic_bins(tone, n)
                self.assertEqual(len(found), len(set(found)))
                self.assertNotIn(0, found)
                self.assertNotIn(tone, found)
                self.assertTrue(all(0 < k <= n // 2 for k in found))

    def test_thd_counts_a_harmonic_that_aliases(self):
        """-20 dBc third harmonic of bin 201 in 1024 samples lands in bin 421."""
        n, tone = 1024, 201
        x = [round(512 + 400 * math.sin(2 * math.pi * tone * i / n)
                   + 40 * math.sin(2 * math.pi * 3 * tone * i / n)) for i in range(n)]
        result = dyn.analyze(x, tone, n_bits=N_BITS)
        self.assertEqual(result["harmonic_bins"][:2], [402, 421])
        self.assertEqual(result["spur_bin"], 421)
        self.assertAlmostEqual(result["thd_db"], -20.0, delta=0.2)
        failures = dyn.grade(result, {"thd_db": {"max": -40.0}})
        self.assertEqual([f["metric"] for f in failures], ["thd_db"])

    def test_ideal_ten_bit_quantizer_approaches_the_textbook_snr(self):
        """An ideal 10-bit quantizer reads ~61.96 dB (6.02*10 + 1.76) on a long record."""
        self.assertAlmostEqual(dyn.ideal_snr_db(10), 61.96, places=9)
        for n, tone_bin in ((2048, 165), (N, BIN), (8192, 757)):
            with self.subTest(n=n, tone_bin=tone_bin):
                result = dyn.analyze(ideal_stream(n, tone_bin), tone_bin, N_BITS)
                self.assertLess(abs(result["sndr_db"] - 61.96), 0.5)
                self.assertLess(abs(result["enob_bit"] - 10.0), 0.1)
                self.assertEqual(result["n_at_rails"], 0)

    def test_ideal_full_scale_sine_has_no_missing_code(self):
        codes = dyn.ideal_quantized_sine(N, BIN, 1.0, N_BITS)
        self.assertEqual(sorted(set(codes)), list(range(1024)))
        result = dyn.analyze(codes, BIN, N_BITS)
        self.assertGreater(result["n_at_rails"], 0)   # a full-scale sine touches both rails

    def test_ideal_quantizer_plus_noise_of_known_sigma(self):
        """Noise adds in power: SNDR ~ 10*log10(A^2/2 / (Q^2/12 + sigma^2))."""
        amplitude, sigma = 0.99 * 512, 0.5
        rng = random.Random(103)
        codes = [
            dyn.ideal_quantize(v + rng.gauss(0, sigma), N_BITS)
            for v in dyn.sine_samples(N, BIN, amplitude, 0.0, 512.0)
        ]
        result = dyn.analyze(codes, BIN, N_BITS)
        expected = 10 * math.log10(amplitude**2 / 2 / (1 / 12 + sigma**2))
        self.assertLess(abs(result["sndr_db"] - expected), 0.5)
        noiseless = dyn.analyze(ideal_stream(), BIN, N_BITS)
        self.assertLess(result["sndr_db"], noiseless["sndr_db"] - 5.0)

    def test_more_noise_lowers_sndr_monotonically(self):
        previous = math.inf
        for sigma in (0.0, 0.25, 0.5, 1.0, 2.0):
            rng = random.Random(7)
            codes = [
                dyn.ideal_quantize(v + rng.gauss(0, sigma), N_BITS)
                for v in dyn.sine_samples(1024, 63, 0.99 * 512, 0.0, 512.0)
            ]
            sndr = dyn.analyze(codes, 63, N_BITS)["sndr_db"]
            self.assertLess(sndr, previous)
            previous = sndr


class TestPlantedFailures(unittest.TestCase):
    """Negative controls: each planted defect must move the figure that
    catches it, and must fail limits the ideal stream meets."""

    def setUp(self):
        self.ideal_codes = ideal_stream()
        self.ideal = dyn.analyze(self.ideal_codes, BIN, N_BITS)
        self.assertEqual(dyn.grade(self.ideal, IDEAL_LIMITS), [])

    def _failing_metrics(self, codes):
        failures = dyn.grade(dyn.analyze(codes, BIN, N_BITS), IDEAL_LIMITS)
        return {failure["metric"]: failure["kind"] for failure in failures}

    def test_stuck_bit_collapses_enob_and_sfdr(self):
        for bit in (5, 9):
            with self.subTest(bit=bit):
                planted = [code & ~(1 << bit) for code in self.ideal_codes]
                self.assertNotEqual(planted, self.ideal_codes)
                result = dyn.analyze(planted, BIN, N_BITS)
                self.assertLess(result["enob_bit"], 7.0)
                self.assertLess(result["sfdr_db"], 40.0)
                self.assertEqual(result["peak_bin"], BIN)
                failing = self._failing_metrics(planted)
                self.assertEqual(failing.get("enob_bit"), "min")
                self.assertEqual(failing.get("sfdr_db"), "min")

    def test_a_stuck_lsb_is_still_caught_by_enob(self):
        planted = [code & ~1 for code in self.ideal_codes]
        result = dyn.analyze(planted, BIN, N_BITS)
        self.assertLess(result["enob_bit"], self.ideal["enob_bit"] - 0.5)
        self.assertEqual(self._failing_metrics(planted).get("enob_bit"), "min")

    def test_clipping_raises_harmonic_distortion(self):
        planted = dyn.ideal_quantized_sine(N, BIN, 1.25, N_BITS)
        result = dyn.analyze(planted, BIN, N_BITS)
        self.assertGreater(result["n_at_rails"], 100)
        self.assertGreater(result["thd_db"], self.ideal["thd_db"] + 20.0)
        self.assertLess(result["sfdr_db"], self.ideal["sfdr_db"] - 20.0)
        failing = self._failing_metrics(planted)
        self.assertEqual(failing.get("thd_db"), "max")
        self.assertEqual(failing.get("sfdr_db"), "min")

    def test_planted_spur_lowers_sfdr(self):
        planted = [v + s for v, s in zip(
            self.ideal_codes, dyn.sine_samples(N, 97, 3.0, 0.4),
        )]
        result = dyn.analyze(planted, BIN, N_BITS)
        self.assertEqual(result["spur_bin"], 97)
        self.assertLess(result["sfdr_db"], 50.0)
        self.assertEqual(self._failing_metrics(planted).get("sfdr_db"), "min")

    def test_a_single_missing_code_is_invisible_to_the_fft(self):
        """One 1-LSB error in 4096 samples is under the quantization floor:
        the FFT still passes, and only the code-density grader sees it."""
        planted = [511 if code == 512 else code for code in self.ideal_codes]
        self.assertNotIn(512, planted)
        result = dyn.analyze(planted, BIN, N_BITS)
        self.assertLess(abs(result["sndr_db"] - self.ideal["sndr_db"]), 0.1)
        self.assertEqual(dyn.grade(result, IDEAL_LIMITS), [])
        # ...while a ramp capture of the same defect fails the density grader.
        levels = st.ideal_ramp(N_BITS)
        levels[500] = levels[499]
        codes = st.quantize([i / 64 + 0.007 for i in range(1024 * 64)], levels, N_BITS)
        linearity = st.analyze_histogram(st.histogram_from_codes(codes, N_BITS), N_BITS)
        self.assertEqual(linearity["missing_codes"], [500])
        self.assertEqual(st.grade(linearity, {"missing_code_count": {"max": 0}})[0]["kind"], "max")

    def test_wrong_tone_bin_is_visible_as_a_non_tone_peak(self):
        result = dyn.analyze(self.ideal_codes, 97, N_BITS)
        self.assertEqual(result["peak_bin"], BIN)
        self.assertNotEqual(result["peak_bin"], 97)
        self.assertLess(result["sndr_db"], 0.0)

    def test_grade_checks_only_the_metrics(self):
        self.assertEqual(dyn.grade(self.ideal, {"sndr_db": {"min": 0.0}}), [])
        with self.assertRaises(grade.LimitsError):
            dyn.grade(self.ideal, {"spectrum": {"max": 1.0}})


class TestValidation(unittest.TestCase):
    def test_missing_or_non_finite_code_is_refused(self):
        for bad in (None, math.nan, math.inf, "512", True):
            with self.subTest(code=bad), self.assertRaises(ValueError):
                dyn.analyze([512] * 63 + [bad], 7, N_BITS)

    def test_out_of_range_code_is_refused(self):
        for bad in (-1, 1024, 1e6):
            with self.subTest(code=bad), self.assertRaises(ValueError) as caught:
                dyn.analyze([512] * 63 + [bad], 7, N_BITS)
            self.assertIn("outside", str(caught.exception))

    def test_bad_n_bits_and_n_harmonics_are_refused(self):
        for bad in (0, True, 10.0, "10"):
            with self.subTest(n_bits=bad), self.assertRaises(ValueError):
                dyn.analyze(ideal_stream(64, 7), 7, bad)
        for bad in (-1, True, 2.0):
            with self.subTest(n_harmonics=bad), self.assertRaises(ValueError):
                dyn.analyze(ideal_stream(64, 7), 7, N_BITS, n_harmonics=bad)

    def test_codes_must_be_a_sequence(self):
        for bad in (512, "512", None):
            with self.subTest(codes=bad), self.assertRaises(ValueError):
                dyn.analyze(bad, 7, N_BITS)

    def test_too_short_a_record_is_refused(self):
        for codes in ([], [512] * 4, [512] * 7):
            with self.subTest(length=len(codes)), self.assertRaises(ValueError):
                dyn.analyze(codes, 1, N_BITS)

    def test_thd_is_none_when_no_harmonic_is_requested_and_grading_says_so(self):
        """With ``n_harmonics=0`` there is nothing to sum; THD is None, not a number."""
        result = dyn.analyze(ideal_stream(64, 17), 17, N_BITS, n_harmonics=0)
        self.assertEqual(result["harmonic_bins"], [])
        self.assertIsNone(result["thd_db"])
        self.assertEqual(result["harmonic_power"], 0.0)
        self.assertGreater(result["sndr_db"], 50.0)
        failures = dyn.grade(result, {"thd_db": {"max": -10.0}})
        self.assertEqual(failures[0]["kind"], "nonfinite")


if __name__ == "__main__":
    unittest.main()
