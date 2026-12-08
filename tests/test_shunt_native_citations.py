"""Regression tests for native Shunt A/B answer citations (no API calls)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "shunt"))
import native_pair_github as bench


class TestCitationForms(unittest.TestCase):
    def _answer(self, source):
        return ("Cache key combines user and region with a colon. "
                "The invalidate method removes entries and the TTL is 300. " + source)

    def test_named_file_line_reference(self):
        g = bench.grade(self._answer("In synthetic_cache.py:5 and synthetic_cache.py:17."))
        self.assertTrue(g["checks"]["line_citations"])
        self.assertTrue(g["passed"])

    def test_simple_line_reference(self):
        self.assertTrue(bench.grade(self._answer("See L12 and L17."))["passed"])

    def test_plain_line_reference(self):
        self.assertTrue(bench.grade(self._answer("At line 12."))["passed"])

    def test_no_line_reference_rejected(self):
        self.assertFalse(bench.grade(self._answer("See the functions above."))["passed"])


if __name__ == "__main__":
    unittest.main()
