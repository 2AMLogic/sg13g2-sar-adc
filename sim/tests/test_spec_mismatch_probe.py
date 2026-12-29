"""The cap_cmim probe must fail on a failed, partial or uncontrolled run."""

import importlib.util
import math
import subprocess
import unittest
from pathlib import Path
from unittest import mock

PROBE = Path(__file__).resolve().parents[2] / "spec" / "dr-0001-support" / "cmim_mismatch_probe.py"
spec = importlib.util.spec_from_file_location("dr_0001_probe", PROBE)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def output(sides, count=probe.INSTANCES, spread=0.0):
    lines = []
    for n in range(len(sides)):
        for k in range(count):
            current = 2 * math.pi * 1e6 * 14e-15 * (1 + spread * (k % 2))
            lines.append(f"Index frequency v{chr(ord('a') + n)}{k}#branch")
            lines.append(f"0 1.0e+06 0.0, {-current:.12e}")
    return "\n".join(lines)


class ProbeFailures(unittest.TestCase):
    def run_probe(self, stdout, returncode=0):
        done = subprocess.CompletedProcess([], returncode, stdout, "")
        with mock.patch.object(probe.subprocess, "run", return_value=done):
            return probe.run("/nonexistent", probe.SIDES_UM, 0)

    def test_complete_run_passes_the_control(self):
        caps = self.run_probe(output(probe.SIDES_UM))
        self.assertEqual([len(v) for v in caps.values()], [probe.INSTANCES] * 2)
        probe.check_control(caps)

    def test_simulator_failure_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "exited 1"):
            self.run_probe(output(probe.SIDES_UM), returncode=1)

    def test_partial_run_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "no reading"):
            self.run_probe(output(probe.SIDES_UM, count=2))

    def test_non_finite_reading_is_rejected(self):
        text = output(probe.SIDES_UM) + "\nIndex frequency va0#branch\n0 1.0e+06 nan, 0.0"
        with self.assertRaisesRegex(ValueError, "unusable"):
            self.run_probe(text)

    def test_control_with_spread_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "not zero"):
            probe.check_control(self.run_probe(output(probe.SIDES_UM, spread=0.003)))


if __name__ == "__main__":
    unittest.main()
