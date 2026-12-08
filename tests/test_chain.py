import tempfile
import unittest
from pathlib import Path
from workledger.chain import run_mock_chain, verify_mock_chain

class ChainTests(unittest.TestCase):
    def test_three_models(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chain.owlpack"
            models = ["qwen/qwen3.5-9b", "deepseek/deepseek-v3.2", "anthropic/claude-haiku-5.5"]
            result = run_mock_chain("synthetic task", models, path)
            self.assertFalse(result["real_inference"])
            self.assertEqual(verify_mock_chain(path)["steps"], 3)

    def test_empty_chain(self):
        with self.assertRaises(ValueError):
            run_mock_chain("synthetic", [], "/tmp/no-chain.owlpack")

if __name__ == "__main__":
    unittest.main()
