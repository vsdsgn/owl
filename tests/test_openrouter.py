import os
import unittest
from unittest.mock import patch
from workledger.openrouter import infer, build_request

class TransportTests(unittest.TestCase):
    def test_dry_run_no_key(self):
        with patch.dict(os.environ, {}, clear=True):
            result = infer("qwen/qwen3.5-9b", [{"role": "user", "content": "synthetic handoff"}])
            self.assertFalse(result["executed"])
            self.assertEqual(result["request"]["max_tokens"], 96)

    def test_explicit_execution_requires_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                infer("qwen/qwen3.5-9b", [{"role": "user", "content": "synthetic handoff"}], execute=True)

    def test_reject_real_context(self):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "dummy"}):
            with self.assertRaises(ValueError):
                infer("qwen/qwen3.5-9b", [{"role": "user", "content": "private customer data"}], execute=True)

    def test_mock_transport(self):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "dummy"}):
            result = infer("qwen/qwen3.5-9b", [{"role": "user", "content": "synthetic handoff"}], execute=True, transport=lambda body, key: {"model": body["model"], "choices": [{"message": {"content": "ACK"}}], "usage": {"total_tokens": 8}})
            self.assertTrue(result["executed"])
            self.assertEqual(result["content"], "ACK")

    def test_reject_unknown_model(self):
        with self.assertRaises(ValueError):
            build_request("unknown/model", [{"role": "user", "content": "synthetic handoff"}])

if __name__ == "__main__":
    unittest.main()
