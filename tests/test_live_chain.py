import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from workledger.live_chain import run_chain, verify_chain

class LiveChainTests(unittest.TestCase):
    def test_dry_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dry.owlpack"
            run_chain(path)
            self.assertEqual(verify_chain(path)["steps"], 3)

    def test_injected_transport(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "injected.owlpack"
            def transport(body, key):
                return {"model": body["model"], "choices": [{"message": {"content": "Synthetic ACK"}}], "usage": {"total_tokens": 12, "cost": 0.001}}
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "dummy", "OWL_ALLOW_LIVE_SYNTHETIC": "YES"}):
                run_chain(path, execute=True, transport=transport)
            result = verify_chain(path)
            self.assertTrue(result["executed"])
            self.assertEqual(result["steps"], 3)

if __name__ == "__main__":
    unittest.main()
