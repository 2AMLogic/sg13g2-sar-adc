"""Check the sampling sequence, CDAC decode and latch polarity of the spec.

Charge-conservation arithmetic for `spec/target-spec.md` ("Latch-output
mapping", "Controller-to-CDAC decode") driven with the trial words of
`rtl/sar_ctrl.v`. It models ideal switches and is not circuit evidence.
"""

import unittest

VREF = 1.2
VCM = VREF / 2
LSB = 2 * VREF / 1024
UNITS = 512


def top_node(vin, reference_units, c_parasitic):
    """Top-plate voltage after sampling `vin` and then moving bottom plates.

    The clamp holds the top node at VCM with all 512 bottom plates at `vin`.
    It opens first, so the node's charge is fixed. Then `reference_units`
    (a list of (units, volts)) leave VCM and the rest stay there.
    """
    charge = UNITS * (VCM - vin) + c_parasitic * VCM
    moved = sum(n for n, _ in reference_units)
    bottom = (UNITS - moved) * VCM + sum(n * v for n, v in reference_units)
    return (charge + bottom) / (UNITS + c_parasitic)


def convert(vdiff, c_parasitic=0.0, invert_latch=False):
    vinp, vinn = VCM + vdiff / 2, VCM - vdiff / 2
    dac = 1 << 9
    for bit in range(9, -1, -1):
        p, n = [], []
        for j in range(8, bit - 1, -1):
            up = (dac >> (j + 1)) & 1
            p.append((1 << j, VREF if up else 0.0))
            n.append((1 << j, 0.0 if up else VREF))
        # cmp = 1 when the VINN side's top node is the higher one.
        cmp = top_node(vinn, n, c_parasitic) > top_node(vinp, p, c_parasitic)
        if cmp == invert_latch:
            dac &= ~(1 << bit)
        if bit:
            dac |= 1 << (bit - 1)
    return dac


class SamplingDecode(unittest.TestCase):
    def test_sign_of_the_input_decides_the_msb(self):
        for c_parasitic in (0.0, 40.0):
            with self.subTest(c_parasitic=c_parasitic):
                self.assertEqual(convert(LSB / 2, c_parasitic) >> 9, 1)
                self.assertEqual(convert(-LSB / 2, c_parasitic) >> 9, 0)

    def test_every_code_is_produced_at_its_midpoint(self):
        for c_parasitic in (0.0, 40.0):
            with self.subTest(c_parasitic=c_parasitic):
                codes = [convert((k - 511.5) * LSB, c_parasitic) for k in range(1024)]
                self.assertEqual(codes, list(range(1024)))

    def test_inverted_latch_output_clears_a_positive_input_msb(self):
        self.assertEqual(convert(VREF / 2, invert_latch=True) >> 9, 0)


if __name__ == "__main__":
    unittest.main()
