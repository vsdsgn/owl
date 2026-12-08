"""Offline mocked real-Claude-shaped 14-turn OpenRouter transport tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.assets import pack_bundle, unpack_bundle
from workledger.openrouter_probe import ALLOWED_MODEL
from workledger.openrouter_real_claude_one_shot import (
    EXPECTED_MESSAGES, parse_private_request, run, verify_saved,
)
from workledger.portable import canonical, digest
from workledger.vendor_requests import build_request


def fake_request():
    messages = []
    for i in range(EXPECTED_MESSAGES):
        messages.append({
            "role": "user" if i % 2 == 0 else "assistant",
            "content": "SYNTHETIC_CLAUDE_VISIBLE_TURN_" + str(i),
        })
    envelope = {
        "schema": "owl-context-envelope-1", "source": "fixture",
        "goal": "SYNTHETIC_FINAL_GOAL",
        "messages": messages, "tool_events": [], "attachments": [],
    }
    request = build_request(envelope, "openrouter", ALLOWED_MODEL,
                            max_output_tokens=384)["body"]
    request = dict(request, stream=False, tool_choice="none",
                   reasoning={"enabled": False}, usage={"include": True})
    return canonical(request).decode(), digest(canonical(request))


BALANCE = {"data": {"limit": 50, "limit_remaining": 49,
                   "limit_reset": "monthly", "is_management_key": False,
                   "is_provisioning_key": False, "include_byok_in_limit": True}}
RESPONSE = {
    "id": "synth-e2e", "model": ALLOWED_MODEL,
    "choices": [{"finish_reason": "stop",
                 "message": {"role": "assistant",
                             "content": "SYNTHETIC_AGENT_2_CONTINUES_TASK",
                             "reasoning": None,
                             "reasoning_details": [{"type": "reasoning.text",
                                                   "text": "SYNTHETIC_HIDDEN"}]}}],
    "usage": {"cost": 0.0005, "prompt_tokens": 90, "completion_tokens": 30},
}


class RealClaudeOneShotTests(unittest.TestCase):
    def test_exact_14_turns_validate_as_private_evidence(self):
        data, sha = fake_request()
        source, req = parse_private_request(data, sha)
        self.assertEqual(len(source["messages"]), 14)
        self.assertEqual(source["goal"], "SYNTHETIC_FINAL_GOAL")
        self.assertEqual(req["tool_choice"], "none")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            parse_private_request(data, "0" * 64)
        bad = json.loads(data)
        bad["messages"][4]["content"] = "TAMPERED"
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            parse_private_request(json.dumps(bad), sha)

    def test_one_paid_mock_call_then_offline_verify_complete_prefix(self):
        data, sha = fake_request()
        seen = []
        def mock(method, endpoint, key, body=None):
            seen.append(method)
            self.assertEqual(key, "sk-or-test-key")
            return BALANCE if method == "GET" else RESPONSE
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = root/"done"
            result = run("sk-or-test-key", data, out, mock, expected_sha256=sha)
            self.assertEqual(result["source_messages"], 14)
            self.assertEqual(result["returned_messages"], 16)
            self.assertEqual(seen, ["GET", "POST"])
            check = verify_saved(out, sha)
            self.assertEqual(check["status"],
                "VERIFIED_OFFLINE_PROVIDER_EVIDENCE")
            self.assertFalse(check["provider_authenticity_verified"])
            self.assertEqual(check["network_calls_during_verification"], 0)
            self.assertEqual(check["returned_messages"], 16)
            receipt = json.loads((out/"receipt.json").read_text())
            self.assertTrue(receipt["reasoning_details_omitted"])
            self.assertNotIn("SYNTHETIC_HIDDEN",
                             (out/"receipt.json").read_text())
            self.assertFalse(receipt["native_session_resumed"])
            with self.assertRaises(ValueError):
                run("sk-or-test-key", data, out, mock, expected_sha256=sha)
            self.assertEqual(seen, ["GET", "POST"])

    def test_resealed_receipt_semantics_tampering_rejected(self):
        data, sha = fake_request()

        def mock(method, endpoint, key, body=None):
            return BALANCE if method == "GET" else RESPONSE

        mutations = (
            ("reported-cost", "receipt.json", "provider_cost_reported_usd", .1),
            ("usage", "receipt.json", "completion_tokens", 1000),
            ("hidden-loss", "receipt.json", "reasoning_details_omitted", False),
            ("source-claim", "receipt.json",
             "source_was_real_selected_claude_visible_history", False),
            ("source-count", "receipt.json", "source_visible_messages", 13),
            ("preflight", "attempt.json", "preflight", {
                "limit_usd": 500, "remaining_usd": 400,
                "limit_periodically_resets": True,
            }),
            ("extra", "receipt.json", "new_unchecked_field", "bogus"),
        )
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for title, filename, key, value in mutations:
                with self.subTest(title=title):
                    output = root / title
                    run("sk-or-test-key", data, output, mock, expected_sha256=sha)
                    record = output / filename
                    changed = json.loads(record.read_text())
                    changed[key] = value
                    record.write_bytes(canonical(changed))
                    with self.assertRaisesRegex(
                            ValueError, "semantics|cost|usage|preflight|omission"):
                        verify_saved(output, sha)

    def test_resealed_returned_archive_must_preserve_full_envelope(self):
        data, sha = fake_request()

        def mock(method, endpoint, key, body=None):
            return BALANCE if method == "GET" else RESPONSE

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for field in ("source", "goal"):
                with self.subTest(field=field):
                    output = root / field
                    run("sk-or-test-key", data, output, mock, expected_sha256=sha)
                    archive = output / "returned.owlpack"
                    envelope, _, _ = unpack_bundle(archive)
                    envelope[field] = "ALTERED_WHILE_KEEPING_ALL_MESSAGES"
                    repacked = root / ("repacked-" + field + ".owlpack")
                    pack_bundle(envelope, {}, repacked)
                    archive.write_bytes(repacked.read_bytes())
                    receipt = output / "receipt.json"
                    changed = json.loads(receipt.read_text())
                    changed["returned_archive_sha256"] = digest(archive.read_bytes())
                    receipt.write_bytes(canonical(changed))
                    with self.assertRaisesRegex(ValueError, "changed original"):
                        verify_saved(output, sha)

    def test_fallback_rejected_without_faking_success(self):
        data, sha = fake_request()
        operations = []
        def mock(method, endpoint, key, body=None):
            operations.append(method)
            return BALANCE if method == "GET" else dict(RESPONSE, model="other/model")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)/"out"
            with self.assertRaisesRegex(ValueError, "fallback"):
                run("sk-or-test-key", data, out, mock, expected_sha256=sha)
            self.assertEqual(operations, ["GET", "POST"])
            self.assertFalse((out/"receipt.json").exists())

    def test_invalid_request_never_contacts_provider(self):
        data, sha = fake_request()
        bad = json.loads(data)
        bad["messages"][-1]["content"] = "DO_NOT_EXFILTRATE"
        seen = []
        def mock(*args):
            seen.append(1)
            raise AssertionError("must not call transport")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                run("sk-or-test-key", json.dumps(bad), Path(d)/"out",
                    mock, expected_sha256=sha)
            self.assertEqual(seen, [])


if __name__ == "__main__":
    unittest.main()
