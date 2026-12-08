"""Mock transport acceptance for an explicitly bounded source-bound live probe."""
import json
import tempfile
import unittest
from pathlib import Path

from workledger.project_source_live_probe import (
    run, verify_saved, SEED_TEXT, SEED_SHA256, MODEL, _request_body
)
from workledger.project_source_bridge import verify_route


class SourceBoundLiveProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="owl-source-live-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.calls = []

    def transport(self, method, url, key, body=None):
        self.calls.append((method, url))
        self.assertEqual(key, "sk-or-test-fixture")
        if method == "GET":
            return {"data": {
                "limit": 50, "limit_remaining": 49.99, "limit_reset": None,
                "is_management_key": False, "is_provisioning_key": False,
                "include_byok_in_limit": True,
            }}
        self.assertEqual(method, "POST")
        self.assertEqual(body["model"], MODEL)
        self.assertIn(SEED_SHA256, json.dumps(body))
        self.assertFalse(body["stream"])
        self.assertEqual(body["tool_choice"], "none")
        return {
            "model": MODEL,
            "choices": [{"finish_reason": "stop", "message": {
                "role": "assistant", "content": "I preserved all three original acceptance requirements."}}],
            "usage": {"prompt_tokens": 250, "completion_tokens": 23,
                      "cost": 0.0004},
        }

    def test_single_model_post_and_exact_source(self):
        out = self.base / "evidence"
        result = run(out, "sk-or-test-fixture", self.transport)
        self.assertEqual([x[0] for x in self.calls], ["GET", "POST"])
        self.assertEqual(result["status"], "VERIFIED_REAL_SOURCE_BOUND_PROVIDER_STEP")
        self.assertEqual(result["reported_cost_usd"], 0.0004)
        self.assertEqual(result["source_sha256"], SEED_SHA256)
        self.assertEqual(verify_saved(out), result)
        self.assertEqual(verify_route(out / "prepared-source")["file_count"], 2)
        self.assertEqual((out / "fixture-source/artifacts/claude_seed.json").read_text(),
                         SEED_TEXT)
        self.assertFalse((out / "transient-provider-response.json").exists())
        self.assertFalse(result["native_agent_migrated"])

    def test_missing_key_rejected_without_model_call(self):
        with self.assertRaisesRegex(ValueError, "missing dedicated"):
            run(self.base / "output", "", self.transport)
        self.assertEqual(self.calls, [])

    def test_unlimited_provider_key_blocked_before_post(self):
        def unsafe(method, url, key, body=None):
            self.calls.append((method, url))
            return {"data": {"limit": None}}
        with self.assertRaises(ValueError):
            run(self.base / "blocked", "sk-or-test-fixture", unsafe)
        self.assertFalse((self.base / "blocked").exists())
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][0], "GET")

    def test_uncertain_post_must_not_retry(self):
        def failing(method, url, key, body=None):
            self.calls.append((method, url))
            if method == "GET":
                return {"data": {
                    "limit": 50, "limit_remaining": 49.99, "limit_reset": None,
                    "is_management_key": False, "is_provisioning_key": False,
                    "include_byok_in_limit": True,
                }}
            raise RuntimeError("provider timeout; outcome unknown")
        out = self.base / "uncertain"
        with self.assertRaisesRegex(RuntimeError, "outcome unknown"):
            run(out, "sk-or-test-fixture", failing)
        self.assertEqual([x[0] for x in self.calls], ["GET", "POST"])
        self.assertEqual(json.loads((out/"attempt.json").read_text())["state"],
                         "POST_OUTCOME_UNKNOWN")
        with self.assertRaises(ValueError):
            run(out, "sk-or-test-fixture", failing)
        self.assertEqual([x[0] for x in self.calls], ["GET", "POST"])

    def test_tampered_accepted_archive_fails(self):
        out = self.base / "evidence"
        run(out, "sk-or-test-fixture", self.transport)
        f = out / "accepted/context.owlpack"
        f.write_bytes(f.read_bytes() + b"tamper")
        with self.assertRaises(ValueError):
            verify_saved(out)


if __name__ == "__main__":
    unittest.main()
