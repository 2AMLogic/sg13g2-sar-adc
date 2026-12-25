"""Hermetic checks on ``verification/negative_controls.py``: no simulator.

The controls themselves need Icarus and cocotb and are run by
``python3 verification/negative_controls.py``. What can be checked without
them is checked here: every fault still applies to the RTL, and only a failing
behavioural test counts as a catch.
"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import negative_controls as controls

FAULT = controls.FAULTS[0]
TESTS = {"test_reset_leaves_controller_idle", FAULT.caught_by}


class TestFaults(unittest.TestCase):
    def test_every_fault_applies_to_the_current_rtl(self):
        rtl = controls.RTL.read_text(encoding="utf-8")
        for fault in controls.FAULTS:
            with self.subTest(fault.name):
                self.assertNotEqual(controls.apply(fault, rtl), rtl)

    def test_a_fault_that_no_longer_applies_is_an_error(self):
        old = FAULT.edits[0][0]
        for rtl in ("module empty; endmodule", old + old):
            with self.assertRaisesRegex(ValueError, "no longer applies"):
                controls.apply(FAULT, rtl)


class TestEscaped(unittest.TestCase):
    def results(self, **bodies):
        """A results file with the named test cases and their child elements."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "results.xml"
        cases = "".join(f'<testcase name="{name}">{body}</testcase>' for name, body in bodies.items())
        path.write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>")
        return path

    def escaped(self, body, code=1, reset=""):
        results = self.results(
            test_reset_leaves_controller_idle=reset, **{FAULT.caught_by: body}
        )
        return controls.escaped(FAULT, code, results, TESTS)

    def test_the_named_test_failing_is_a_catch(self):
        self.assertIsNone(self.escaped("<failure/>"))

    def test_anything_else_is_not(self):
        self.assertIsNotNone(controls.escaped(FAULT, 1, None, TESTS))   # build error
        self.assertIsNotNone(self.escaped(""))                          # test passed
        self.assertIsNotNone(self.escaped("<error/>"))
        self.assertIsNotNone(self.escaped("<failure/>", code=0))
        self.assertIsNotNone(self.escaped("<failure/>", reset="<skipped/>"))
        partial = self.results(**{FAULT.caught_by: "<failure/>"})
        self.assertIsNotNone(controls.escaped(FAULT, 1, partial, TESTS))


class TestMissingTools(unittest.TestCase):
    def test_a_missing_tool_is_exit_2_not_a_skip(self):
        out = io.StringIO()
        with mock.patch.object(controls.regression, "missing_tools", return_value=["no iverilog"]):
            with contextlib.redirect_stdout(out):
                self.assertEqual(controls.main([]), 2)
        self.assertIn("no iverilog", out.getvalue())


if __name__ == "__main__":
    unittest.main()
