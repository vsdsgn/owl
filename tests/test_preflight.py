import os
import unittest
from unittest.mock import patch
from workledger.preflight import preflight

class PreflightTests(unittest.TestCase):
    def test_no_implicit_live_execution(self):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "dummy"}, clear=True):
            self.assertEqual(preflight(execute=True)["reason"], "live_opt_in_missing")

    def test_missing_key(self):
        with patch.dict(os.environ, {"OWL_ALLOW_LIVE_SYNTHETIC": "YES"}, clear=True):
            self.assertEqual(preflight(execute=True)["reason"], "key_not_in_environment")

    def test_explicit_opt_in(self):
        with patch.dict(os.environ, {"OWL_ALLOW_LIVE_SYNTHETIC": "YES", "OPENROUTER_API_KEY": "dummy"}):
            self.assertEqual(preflight(execute=True)["max_output_tokens"], 288)

    def test_step_limit(self):
        with self.assertRaises(ValueError):
            preflight(["qwen/qwen3.5-9b"] * 4)

if __name__ == "__main__":
    unittest.main()
