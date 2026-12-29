"""Hermetic tests of the CDAC generator and linearity analysis (no PDK).

Measurements are synthesised from capacitor values by charge conservation, so
the analysis is checked against inputs whose answer is known by hand.
"""

import random
import statistics
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sim" / "cdac-linearity"), str(ROOT / "design" / "cdac")]

import cdac  # noqa: E402
import gen_cdac  # noqa: E402
import run  # noqa: E402

SIZES = gen_cdac.group_sizes(cdac.WEIGHTS, cdac.UNITS)


def measured(caps_p, caps_n, c_par=0.0):
    """Voltage changes a solver would report for these group capacitances."""
    caps = {"p": caps_p, "n": caps_n}
    names = gen_cdac.group_names(cdac.WEIGHTS)
    out = {}
    for label, drive in cdac.slots():
        for side in gen_cdac.SIDES:
            charge = sum(c * drive.get(f"bot{side}_{n}", 0.0) for n, c in zip(names, caps[side]))
            out[f"v{side}_{label}"] = charge / (sum(caps[side]) + c_par)
    return out


def drawn(rng, sigma_u):
    return [n + rng.gauss(0.0, sigma_u * n**0.5) for n in SIZES]


class Generator(unittest.TestCase):
    def test_every_unit_is_its_own_instance(self):
        text = gen_cdac.array_netlist()
        units = [line.split() for line in text.splitlines() if line.startswith("X")]
        self.assertEqual(len(units), 2 * 512)
        self.assertEqual(len({u[0] for u in units}), 2 * 512)
        self.assertNotIn("m=", text)
        for side in gen_cdac.SIDES:
            for name, size in zip(gen_cdac.group_names(cdac.WEIGHTS), SIZES):
                members = [u for u in units if u[2] == f"bot{side}_{name}"]
                self.assertEqual(len(members), size)
                self.assertEqual({u[1] for u in members}, {f"top{side}"})

    def test_parameters_and_refusals(self):
        self.assertEqual(SIZES, [256, 128, 64, 32, 16, 8, 4, 2, 1, 1])
        self.assertIn("w=5u l=4u", gen_cdac.array_netlist((2, 1), 4, 5, 4))
        self.assertAlmostEqual(gen_cdac.unit_capacitance_f(3, 3), 13.98e-15, delta=1e-20)
        for weights, units in (((256, 128), 384), ((0,), 4), ((), 4)):
            with self.assertRaises(ValueError):
                gen_cdac.group_sizes(weights, units)


class Analysis(unittest.TestCase):
    def test_every_transition_has_a_switching_path(self):
        for level in cdac.ideal_levels():
            signs = cdac.signs_for_level(level)
            self.assertEqual(sum(s * w for s, w in zip(signs, cdac.WEIGHTS)), level)

    def test_ideal_capacitors_have_no_dnl_or_inl(self):
        values = measured([float(n) for n in SIZES], [float(n) for n in SIZES])
        result = cdac.evaluate(values)
        for line in ("best_fit", "endpoint"):
            self.assertLess(result[line]["dnl_abs_max"], 1e-9)
            self.assertLess(result[line]["inl_abs_max"], 1e-9)
        self.assertAlmostEqual(result["gain"], 1.0, places=12)
        self.assertLess(cdac.check_residual_lsb(values), 1e-9)

    def test_planted_msb_error_gives_the_hand_dnl(self):
        caps = [float(n) for n in SIZES]
        caps[0] += 0.5
        dnl = cdac.evaluate(measured(caps, caps))["endpoint"]["dnl_lsb"]
        for code, value in enumerate(dnl):
            if value is None:
                continue
            hand = 510 * 0.5 / 511.5 if code in (511, 512) else -0.5 / 511.5
            self.assertAlmostEqual(value, hand, places=9, msg=f"code {code}")

    def test_parasitic_attenuates_the_input_but_not_the_code_transfer(self):
        caps = [float(n) for n in SIZES]
        values = measured(caps, caps, c_par=25.6)
        result = cdac.evaluate(values)
        self.assertAlmostEqual(result["attenuation"], 1 / 1.05, places=12)
        self.assertAlmostEqual(result["gain"], 1.0, places=12)
        for got, want in zip(cdac.group_capacitances_f(values, "p", 25.6), caps):
            self.assertAlmostEqual(got, want, places=8)

    def test_hand_sigma_agrees_with_a_behavioural_population(self):
        rng, sigma_u = random.Random(1), 1 / 300
        dies = [cdac.evaluate(measured(drawn(rng, sigma_u), drawn(rng, sigma_u)))["endpoint"]
                for _ in range(300)]
        hand = dict(zip(("dnl_lsb", "inl_lsb"), cdac.hand_sigma(sigma_u)))
        for key, sigmas in hand.items():
            # Level 0 (code 512) switches nothing, so its INL is exactly zero.
            for code in (2, 256, 511, 513, 700):
                sample = statistics.stdev(d[key][code] for d in dies)
                # 300 draws: 1-sigma of a sample sigma is 4 %.
                self.assertAlmostEqual(sample / sigmas[code], 1.0, delta=0.13, msg=f"{key} {code}")


class Statistics(unittest.TestCase):
    def test_order_statistic_interval(self):
        data = [float(i) for i in range(1, 2001)]
        result = run.order_ci(data, 0.5)
        self.assertEqual(result["value"], 1000.0)
        low, high = result["ci95"]
        self.assertTrue(955 < low < 1000 < high <= 1045)
        # 1000 samples cannot bound the 99.73rd percentile from above.
        self.assertIsNone(run.order_ci(data[:1000], 0.9973)["ci95"][1])


class Request(unittest.TestCase):
    def test_each_slot_is_read_before_and_after_its_step(self):
        names = [m["name"] for m in cdac.request("b.spice", "cap_typ")["measurements"]]
        self.assertEqual(sorted(names),
                         sorted(f"{n}_{s}" for n in cdac.measure_names() for s in "01"))
        self.assertEqual(cdac.deltas({n: float(n[-1]) for n in names}),
                         {n: 1.0 for n in cdac.measure_names()})


if __name__ == "__main__":
    unittest.main()
