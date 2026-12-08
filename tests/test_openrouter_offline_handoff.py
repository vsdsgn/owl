"""Offline OpenRouter response-to-OWL v2 handoff; no API keys or network."""
import copy
import tempfile
import unittest
from pathlib import Path

from workledger.assets import pack_bundle, unpack_bundle
from workledger.openrouter_probe import SYNTHETIC_ENVELOPE
from workledger.vendor_requests import append_supplied_response


class OpenRouterOfflineHandoffTests(unittest.TestCase):
    def test_optional_metadata_roundtrip_to_bundle(self):
        response = {
            "id": "synthetic-only",
            "model": "google/gemini-3.1-flash-lite",
            "choices": [{
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": "OWL_REAL_PROVIDER_HANDOFF_OK",
                    "reasoning": None,
                    "reasoning_details": [],
                    "audio": None,
                    "tool_calls": None,
                    "annotations": [],
                },
            }],
            "usage": {"prompt_tokens": 14, "completion_tokens": 8, "cost": 0.0001},
        }
        source = copy.deepcopy(SYNTHETIC_ENVELOPE)
        appended = append_supplied_response(source, "openrouter", response)
        self.assertEqual(source, SYNTHETIC_ENVELOPE)
        self.assertEqual(appended["receipt"]["provenance"], "supplied-response-unverified")
        self.assertEqual(appended["envelope"]["messages"][-1]["content"],
                         "OWL_REAL_PROVIDER_HANDOFF_OK")
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "returned.owlpack"
            pack_bundle(appended["envelope"], {}, destination)
            self.assertTrue(destination.is_file())
            self.assertGreater(destination.stat().st_size, 0)
            restored, assets, _manifest = unpack_bundle(destination)
            self.assertEqual(assets, {})
            self.assertEqual(restored, appended["envelope"])
            self.assertEqual(restored["messages"][-1]["content"],
                             "OWL_REAL_PROVIDER_HANDOFF_OK")

    def test_unknown_nontext_fields_still_fail_closed(self):
        response = {
            "choices": [{"finish_reason": "stop", "message": {
                "role": "assistant", "content": "OWL_REAL_PROVIDER_HANDOFF_OK",
                "reasoning_content": "not plain text",
            }}],
        }
        with self.assertRaises(ValueError):
            append_supplied_response(SYNTHETIC_ENVELOPE, "openrouter", response)


if __name__ == "__main__":
    unittest.main()
