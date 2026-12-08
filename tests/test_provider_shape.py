"""Safe provider response diagnostics (no secret values or raw content)."""
import json
import tempfile
import unittest
from pathlib import Path

from workledger.provider_shape import describe_provider_response
from workledger.openrouter_probe import (
    run_one_paid_probe, KEY_ENDPOINT, INFERENCE_ENDPOINT,
)


KEY = "sk-or-synthetic-only-not-a-real-secret"
MODEL = "google/gemini-3.1-flash-lite"


def key_status():
    return {"data": {
        "limit": 0.25, "limit_remaining": 0.25, "limit_reset": None,
        "include_byok_in_limit": True,
        "is_management_key": False, "is_provisioning_key": False,
    }}


def basic_response():
    return {
        "id": "gen-synthetic",
        "model": MODEL,
        "choices": [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": "OWL_REAL_PROVIDER_HANDOFF_OK",
            "reasoning": None, "reasoning_details": [], "tool_calls": [],
        }}],
        "usage": {"prompt_tokens": 24, "completion_tokens": 8,
                  "cost": 0.00002},
    }


class SafeResponseShapeTests(unittest.TestCase):
    def test_shape_excludes_raw_text_and_keeps_cost(self):
        response = basic_response()
        shape = describe_provider_response(response)
        self.assertEqual(shape["reported_cost_usd"], 0.00002)
        self.assertEqual(shape["message_shape"]["reasoning"], "null")
        self.assertEqual(shape["message_shape"]["reasoning_details"], "array-empty")
        self.assertEqual(shape["assistant_text_chars"], len("OWL_REAL_PROVIDER_HANDOFF_OK"))
        self.assertEqual(shape["generation_id"], "gen-synthetic")
        serialized = json.dumps(shape)
        self.assertNotIn("OWL_REAL_PROVIDER_HANDOFF_OK", serialized)
        self.assertNotIn("sk-or-", serialized)

    def test_nonempty_structured_data_disclosed_only_by_type(self):
        response = basic_response()
        response["choices"][0]["message"]["reasoning_details"] = [
            {"type": "hidden", "private_text": "NEVER_PERSIST_THIS"}
        ]
        shape = describe_provider_response(response)
        self.assertEqual(shape["message_shape"]["reasoning_details"],
                         "array-nonempty")
        self.assertNotIn("NEVER_PERSIST_THIS", json.dumps(shape))

    def test_shape_is_persisted_before_strict_projection_error(self):
        class FakeTransport:
            def __init__(self):
                self.calls = []
            def __call__(self, method, endpoint, key, payload=None):
                self.calls.append((method, endpoint))
                if method == "GET":
                    return key_status()
                value = basic_response()
                value["choices"][0]["message"]["reasoning"] = "opaque"
                return value
        fake = FakeTransport()
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "run"
            with self.assertRaises(ValueError):
                run_one_paid_probe(key=KEY, output_dir=str(folder), transport=fake)
            self.assertEqual(fake.calls, [
                ("GET", KEY_ENDPOINT), ("POST", INFERENCE_ENDPOINT)])
            diagnostic = json.loads((folder / "provider-shape.json").read_text())
            self.assertEqual(diagnostic["reported_cost_usd"], 0.00002)
            self.assertEqual(diagnostic["message_shape"]["reasoning"],
                             "string-nonempty")
            self.assertFalse((folder / "returned.owlpack").exists())
            self.assertFalse((folder / "receipt.json").exists())
            self.assertTrue((folder / "attempt.json").exists())


if __name__ == "__main__":
    unittest.main()
