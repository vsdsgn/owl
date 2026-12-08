"""Offline tests of the bounded OpenRouter redacted OWL task handoff."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import unpack_bundle
from workledger.openrouter_probe import ALLOWED_MODEL, KEY_ENDPOINT, INFERENCE_ENDPOINT
from workledger.openrouter_task_one_shot import SOURCE, body, run, validate_key, verify_saved_result

KEY = "sk-or-synthetic-test-key"
BALANCE = {"data": {
    "limit": 50, "limit_remaining": 49.5, "limit_reset": None,
    "is_management_key": False, "is_provisioning_key": False,
    "include_byok_in_limit": True,
}}
ANSWER = {
    "id": "synthetic-test-id", "model": ALLOWED_MODEL,
    "choices": [{"index": 0, "finish_reason": "stop",
                 "message": {"role": "assistant",
                             "content": "Require first selected role user, then test assistant-first rejection.",
                             "reasoning": None,
                             "reasoning_details": [{"type": "reasoning.text",
                                                   "text": "SYNTHETIC_HIDDEN_REASONING"}]}}],
    "usage": {"cost": 0.002, "prompt_tokens": 190, "completion_tokens": 75},
}


class OpenRouterRealTaskTests(unittest.TestCase):
    def test_key_cap_policy(self):
        self.assertEqual(validate_key(BALANCE)["limit_usd"], 50)
        resetting = validate_key({
            "data": dict(BALANCE["data"], limit_reset="monthly")})
        self.assertTrue(resetting["limit_periodically_resets"])
        self.assertFalse(validate_key(BALANCE)["limit_periodically_resets"])
        missing_reset = dict(BALANCE["data"])
        missing_reset.pop("limit_reset")
        with self.assertRaises(ValueError):
            validate_key({"data": missing_reset})
        for patch in (
            {"limit": 51}, {"limit_remaining": 0},
            {"include_byok_in_limit": False},
            {"is_management_key": True}, {"is_provisioning_key": True},
        ):
            obj = {"data": dict(BALANCE["data"], **patch)}
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate_key(obj)

    def test_missing_loss_acknowledgment_fails_before_network(self):
        events = []
        def fake(*args):
            events.append(args)
            return BALANCE
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "new"
            with self.assertRaisesRegex(ValueError, "acknowledgment"):
                run(KEY, output, fake)
            self.assertFalse(output.exists())
            self.assertFalse(events)

    def test_request_limits(self):
        request = body()
        self.assertEqual(request["model"], ALLOWED_MODEL)
        self.assertEqual(request["max_tokens"], 384)
        self.assertEqual(request["tool_choice"], "none")
        self.assertFalse(request["reasoning"]["enabled"])
        self.assertLessEqual(len(request["messages"]), 4)

    def test_provider_reply_roundtrips_to_verified_owl(self):
        events = []

        def fake(method, url, key, data=None):
            events.append((method, url))
            self.assertEqual(key, KEY)
            if method == "GET":
                return {"data": dict(BALANCE["data"], limit_reset="monthly")}
            self.assertEqual(url, INFERENCE_ENDPOINT)
            self.assertEqual(data["tool_choice"], "none")
            return ANSWER

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "new"
            result = run(KEY, output, fake, acknowledge_reasoning_loss=True)
            self.assertEqual(result["status"], "PROVIDER_RESPONSE_VERIFIED")
            self.assertFalse(result["native_resume"])
            self.assertEqual(events, [
                ("GET", KEY_ENDPOINT), ("POST", INFERENCE_ENDPOINT)])
            old, _, _ = unpack_bundle(output / "source.owlpack")
            new, _, _ = unpack_bundle(output / "returned.owlpack")
            self.assertEqual(old, SOURCE)
            self.assertEqual(new["messages"][:2], SOURCE["messages"])
            self.assertNotIn("SYNTHETIC_HIDDEN_REASONING", json.dumps(new))
            receipt = json.loads((output / "receipt.json").read_text())
            self.assertTrue(receipt["reasoning_details_omitted"])
            self.assertEqual(receipt["reasoning_details_item_count"], 1)
            self.assertNotIn("SYNTHETIC_HIDDEN_REASONING",
                             (output / "receipt.json").read_text())
            self.assertEqual(new["messages"][-1]["role"], "assistant")
            self.assertEqual(len(new["messages"]), 4)
            self.assertEqual(len(receipt["reasoning_details_sha256"]), 64)
            self.assertEqual(verify_saved_result(output)["status"], "OFFLINE_EVIDENCE_VERIFIED")
            offline_cli = subprocess.run(
                [sys.executable, "-m", "workledger.openrouter_task_one_shot",
                 str(output), "--verify-only"], capture_output=True, text=True)
            self.assertEqual(offline_cli.returncode, 0, offline_cli.stderr)
            self.assertEqual(json.loads(offline_cli.stdout)["network_calls"], 0)
            with self.assertRaises(ValueError):
                run(KEY, output, fake, acknowledge_reasoning_loss=True)
            self.assertEqual(len(events), 2)

    def test_bad_provider_model_never_fakes_success_or_retries(self):
        events = []
        def fake(method, url, key, data=None):
            events.append(method)
            if method == "GET":
                return BALANCE
            return dict(ANSWER, model="unapproved/fallback")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "new"
            with self.assertRaisesRegex(ValueError, "model mismatch"):
                run(KEY, output, fake, acknowledge_reasoning_loss=True)
            self.assertEqual(events, ["GET", "POST"])
            self.assertTrue((output / "attempt.json").is_file())
            self.assertTrue((output / "provider-shape.json").is_file())
            self.assertFalse((output / "receipt.json").exists())
            self.assertFalse((output / "returned.owlpack").exists())

    def test_verifier_detects_tampered_evidence_and_nonregular_files(self):
        def fake(method, url, key, data=None):
            return BALANCE if method == "GET" else ANSWER

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for kind in ("receipt", "shape", "archive", "symlink", "oversize"):
                with self.subTest(kind=kind):
                    output = root / kind
                    run(KEY, output, fake, acknowledge_reasoning_loss=True)
                    target = output / "receipt.json"
                    if kind == "receipt":
                        value = json.loads(target.read_text())
                        value["native_session_resumed"] = True
                        target.write_text(json.dumps(value))
                    elif kind == "shape":
                        target = output / "provider-shape.json"
                        value = json.loads(target.read_text())
                        value["assistant_text_sha256"] = "0" * 64
                        target.write_text(json.dumps(value))
                    elif kind == "archive":
                        target = output / "returned.owlpack"
                        target.write_bytes(target.read_bytes() + b"tamper")
                    elif kind == "symlink":
                        target = output / "provider-shape.json"
                        copy = root / "shape-copy.json"
                        copy.write_bytes(target.read_bytes())
                        target.unlink()
                        target.symlink_to(copy)
                    else:
                        target = output / "provider-shape.json"
                        with target.open("wb") as stream:
                            stream.truncate(16385)
                    with self.assertRaises(ValueError):
                        verify_saved_result(output)


if __name__ == "__main__":
    unittest.main()
