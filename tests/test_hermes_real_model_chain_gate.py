"""Hermes source acceptance is completed before native imports or side effects."""
import json
import tempfile
import unittest
from pathlib import Path

from interop.hermes_real_model_chain_e2e import (
    validate_synthetic_source, _contains_exact_visible_text,
)
from tests.test_openrouter_two_model_chain import TwoModelLiveChainTests
from workledger.openrouter_two_model_chain import run


class HermesLiveProviderGateTests(unittest.TestCase):
    def _fixture(self, root):
        calls, transport = TwoModelLiveChainTests().transport()
        output = root/"verified-synthetic"
        run("sk-or-test", output, transport)
        return output

    def test_native_outgoing_context_compares_unescaped_text(self):
        first = "Synthetic model answer" + chr(10) + "Another line"
        request = {
            "messages": [
                {"role": "user", "content": "Prompt"},
                {"role": "assistant", "content": first},
                {"role": "assistant", "content": [
                    {"type": "text", "text": "Second real answer"},
                ]},
            ],
        }
        self.assertTrue(_contains_exact_visible_text(request, first))
        self.assertTrue(
            _contains_exact_visible_text(request, "Second real answer"))
        self.assertFalse(
            _contains_exact_visible_text(request, "Missing invisible context"))

    def test_accepted_two_model_context_is_plain_and_complete(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = self._fixture(root)
            source, envelope, first, second = validate_synthetic_source(out)
            self.assertTrue(source.is_file())
            self.assertEqual(len(envelope["messages"]), 6)
            self.assertIn("SYNTHETIC_FIRST_MODEL_RESULT", first)
            self.assertIn("SYNTHETIC_SECOND_MODEL_CRITIQUE", second)
            self.assertEqual(envelope["tool_events"], [])
            self.assertEqual(envelope["attachments"], [])

    def test_tampered_chain_refused_before_native_hermes_import(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = self._fixture(root)
            receipt_path = out/"second"/"receipt.json"
            receipt = json.loads(receipt_path.read_text())
            receipt["model"] = "attacker/changed-model"
            receipt_path.write_text(json.dumps(receipt))
            with self.assertRaises(ValueError):
                validate_synthetic_source(out)

    def test_missing_evidence_refused_without_starting_agent(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                validate_synthetic_source(Path(d)/"no-evidence")


if __name__ == "__main__":
    unittest.main()
