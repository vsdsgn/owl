"""Deterministic mocked transport acceptance for two real OpenRouter turns."""
import json
import tempfile
import unittest
from pathlib import Path

from workledger.openrouter_probe import KEY_ENDPOINT, INFERENCE_ENDPOINT
from workledger.openrouter_two_model_chain import MODELS, run, verify_saved


def mock_response(model, text):
    return {
        "id": "synthetic-model-reply", "model": model,
        "choices": [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": text, "reasoning_details": None,
        }}],
        "usage": {"cost": 0.0006, "prompt_tokens": 90,
                  "completion_tokens": 28},
    }


class TwoModelLiveChainTests(unittest.TestCase):
    def transport(self):
        calls = []
        def send(method, endpoint, key, payload=None):
            self.assertEqual(key, "sk-or-test")
            calls.append((method, endpoint))
            if method == "GET":
                self.assertEqual(endpoint, KEY_ENDPOINT)
                return {"data": {
                    "limit": 50, "limit_remaining": 49.9-0.1*len(calls),
                    "limit_reset": "monthly",
                    "is_management_key": False,
                    "is_provisioning_key": False,
                    "include_byok_in_limit": True,
                }}
            self.assertEqual(endpoint, INFERENCE_ENDPOINT)
            self.assertEqual(payload["tool_choice"], "none")
            self.assertEqual(payload["stream"], False)
            self.assertEqual(payload["reasoning"], {"enabled": False})
            self.assertEqual(payload["usage"], {"include": True})
            index = len([x for x in calls if x[0] == "POST"]) - 1
            self.assertEqual(payload["model"], MODELS[index])
            if index == 1:
                self.assertEqual(len(payload["messages"]), 5)
                self.assertIn("SYNTHETIC_FIRST_MODEL_RESULT",
                              payload["messages"][-2]["content"])
            return mock_response(MODELS[index],
                                 ("SYNTHETIC_FIRST_MODEL_RESULT" if index == 0
                                  else "SYNTHETIC_SECOND_MODEL_CRITIQUE"))
        return calls, send

    def test_two_real_text_turns_with_exact_archived_history(self):
        calls, transport = self.transport()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = root / "chain"
            result = run("sk-or-test", out, transport)
            self.assertEqual(result["continued_messages"], 6)
            self.assertEqual(result["source_messages"], 2)
            self.assertEqual(result["provider_cost_reported_usd"], 0.0012)
            self.assertFalse(result["provider_authenticity_verified"])
            self.assertEqual(result, verify_saved(out))
            self.assertEqual([x[0] for x in calls], ["GET","POST","GET","POST"])
            self.assertEqual(out.stat().st_mode & 0o077, 0)
            self.assertEqual((out/"first").stat().st_mode & 0o077, 0)
            with self.assertRaises(ValueError):
                run("sk-or-test", out, transport)
            self.assertEqual(len(calls), 4)

    def test_second_model_failure_has_attempt_no_retry(self):
        calls, ok = self.transport()
        def fail(method, endpoint, key, payload=None):
            if method == "POST" and payload["model"] == MODELS[1]:
                calls.append((method, endpoint))
                raise TimeoutError("synthetic ambiguous POST outcome")
            return ok(method, endpoint, key, payload)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "failed-chain"
            with self.assertRaises(TimeoutError):
                run("sk-or-test", out, fail)
            self.assertTrue((out/"first"/"receipt.json").exists())
            self.assertTrue((out/"second"/"attempt.json").exists())
            self.assertFalse((out/"second"/"receipt.json").exists())
            with self.assertRaises(ValueError):
                verify_saved(out)
            with self.assertRaises(ValueError):
                run("sk-or-test", out, fail)

    def test_provider_fallback_rejected_after_marker(self):
        calls, ok = self.transport()
        def fallback(method, endpoint, key, payload=None):
            if method == "POST":
                return mock_response("other/model", "wrong")
            return ok(method, endpoint, key, payload)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "fallback"
            with self.assertRaisesRegex(ValueError, "fallback"):
                run("sk-or-test", out, fallback)
            self.assertTrue((out/"first"/"attempt.json").exists())
            self.assertFalse((out/"first"/"receipt.json").exists())

    def test_resealed_second_answer_tampering_detected(self):
        _, transport = self.transport()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = root / "chain"
            run("sk-or-test", out, transport)
            receipt_path = out/"second"/"receipt.json"
            receipt = json.loads(receipt_path.read_text())
            receipt["tokens_in"] += 1
            receipt_path.write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError, "token usage"):
                verify_saved(out)

    def test_key_preflight_fails_before_any_paid_call(self):
        calls = []
        def invalid(method, endpoint, key, payload=None):
            calls.append(method)
            return {"data": {"limit": 5000, "limit_remaining": 5000,
                             "limit_reset": "monthly",
                             "is_management_key": False,
                             "is_provisioning_key": False,
                             "include_byok_in_limit": True}}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = root/"blocked"
            with self.assertRaisesRegex(ValueError, "key"):
                run("sk-or-test", out, invalid)
            self.assertEqual(calls, ["GET"])
            self.assertFalse((out/"first").exists())


if __name__ == "__main__":
    unittest.main()
