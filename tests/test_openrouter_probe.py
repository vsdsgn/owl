"""One-shot paid-provider guard tests; ALL endpoints are fake/in-memory."""
import copy
import json
from workledger.portable import canonical, digest
import os
import tempfile
import unittest
from pathlib import Path

from workledger.assets import unpack_bundle
from workledger.openrouter_probe import (
    ALLOWED_MODEL, HARD_LIFETIME_USD, INFERENCE_ENDPOINT, KEY_ENDPOINT,
    dry_run, https_json, check_live_key_only, run_one_paid_probe, validate_provider_cap,
)


FAKE_KEY = "sk-or-v1-synthetic-unit-test-token-never-real"


def key_info(remaining=0.25):
    return {"data": {
        "limit": 0.25, "limit_remaining": remaining,
        "limit_reset": None,
        "is_management_key": False, "is_provisioning_key": False,
        "include_byok_in_limit": True,
    }}


def model_reply():
    return {
        "id": "gen-synthetic-0001",
        "model": ALLOWED_MODEL,
        "choices": [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": "OWL_REAL_PROVIDER_HANDOFF_OK",
        }}],
        "usage": {"prompt_tokens": 29, "completion_tokens": 8,
                  "total_tokens": 37, "cost": 0.00012},
    }


class FakeTransport:
    def __init__(self, *, pre=None, post=None, reply=None):
        self.pre = key_info() if pre is None else pre
        self.post = key_info(0.24988) if post is None else post
        self.reply = model_reply() if reply is None else reply
        self.calls = []
        self.raise_on_post = False

    def __call__(self, method, endpoint, key, payload=None):
        self.calls.append((method, endpoint))
        if key != FAKE_KEY:
            raise AssertionError("unexpected test credential")
        if method == "GET":
            return copy.deepcopy(self.pre if len(self.calls) == 1 else self.post)
        if self.raise_on_post:
            raise ConnectionError("synthetic timeout; unknown paid outcome")
        if method != "POST" or endpoint != INFERENCE_ENDPOINT:
            raise AssertionError("unapproved fake transport call")
        assert payload["model"] == ALLOWED_MODEL
        assert payload["max_tokens"] == 48
        assert payload["stream"] is False
        assert payload["usage"] == {"include": True}
        assert payload["reasoning"] == {"enabled": False}
        self.last_paid_body_sha = digest(canonical(payload))
        assert not any("tools" in payload for _ in [0])
        return copy.deepcopy(self.reply)


class OpenRouterProbeTests(unittest.TestCase):
    def test_dry_run_is_network_free_and_synthetic(self):
        preview = dry_run()
        self.assertEqual(preview["state"], "DRY_RUN_NO_NETWORK")
        self.assertEqual(preview["external_calls"], 0)
        self.assertTrue(preview["synthetic_only"])
        self.assertTrue(preview["usage_accounting_requested"])
        self.assertEqual(preview["hard_provider_key_cap_usd"], 0.25)
        self.assertEqual(len(preview["request_sha256"]), 64)
        with self.assertRaises(ValueError):
            dry_run("some/expensive-model")

    def test_validates_explicit_nonresetting_provider_key_limit(self):
        self.assertEqual(validate_provider_cap(key_info())["cap_usd"], 0.25)
        variants = []
        for field, value in [
            ("limit", None), ("limit", 0.50), ("limit", True),
            ("limit_reset", "monthly"), ("limit_remaining", 0),
            ("limit_remaining", 0.251),
            ("is_management_key", True),
            ("is_provisioning_key", True),
            ("include_byok_in_limit", False),
        ]:
            variant = key_info()
            variant["data"][field] = value
            variants.append((field, variant))
        for field, variant in variants:
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_provider_cap(variant)
        self.assertEqual(
            validate_provider_cap(key_info(0), before_paid_call=False)["remaining_usd_before"],
            0
        )

    def test_live_key_readiness_calls_only_get_without_post(self):
        fake = FakeTransport()
        result = check_live_key_only(key=FAKE_KEY, transport=fake)
        self.assertEqual(result["state"], "LIFETIME_KEY_CAP_VERIFIED_NO_PAID_CALL")
        self.assertEqual(result["paid_requests"], 0)
        self.assertTrue(result["ready_for_explicit_one_shot"])
        self.assertEqual(fake.calls, [("GET", KEY_ENDPOINT)])
        bad = key_info()
        bad["data"]["limit"] = None
        bad_fake = FakeTransport(pre=bad)
        with self.assertRaises(ValueError):
            check_live_key_only(key=FAKE_KEY, transport=bad_fake)
        self.assertEqual(bad_fake.calls, [("GET", KEY_ENDPOINT)])

    def test_successful_one_paid_call_creates_offline_verifiable_owl(self):
        fake = FakeTransport()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "paid-probe"
            receipt = run_one_paid_probe(
                key=FAKE_KEY, output_dir=str(root), transport=fake
            )
            self.assertEqual(fake.calls, [
                ("GET", KEY_ENDPOINT), ("POST", INFERENCE_ENDPOINT),
                ("GET", KEY_ENDPOINT)
            ])
            self.assertEqual(receipt["external_provider_calls"], 1)
            self.assertEqual(receipt["status"], "PROVIDER_REPLY_AND_KEY_CAP_VERIFIED")
            envelope, assets, _ = unpack_bundle(root / "returned.owlpack")
            self.assertEqual(assets, {})
            self.assertEqual(envelope["messages"][-1]["content"],
                             "OWL_REAL_PROVIDER_HANDOFF_OK")
            self.assertTrue((root / "attempt.json").is_file())
            attempt = json.loads((root / "attempt.json").read_text())
            self.assertEqual(attempt["request_sha256"], fake.last_paid_body_sha)
            self.assertEqual(dry_run()["request_sha256"], fake.last_paid_body_sha)
            stored = json.loads((root / "receipt.json").read_text())
            self.assertEqual(stored["reported_usage_cost_credits"], 0.00012)
            self.assertEqual(stored["key_cap_usd"], HARD_LIFETIME_USD)
            self.assertEqual(stored["key_remaining_after"], 0.24988)
            self.assertEqual(os.stat(root).st_mode & 0o077, 0)
            self.assertEqual(os.stat(root / "receipt.json").st_mode & 0o077, 0)
            with self.assertRaises(FileExistsError):
                run_one_paid_probe(
                    key=FAKE_KEY, output_dir=str(root), transport=fake
                )
            self.assertEqual(fake.calls[-1], ("GET", KEY_ENDPOINT))

    def test_uncapped_key_never_posts_or_creates_attempt_marker(self):
        bad = key_info()
        bad["data"]["limit"] = None
        fake = FakeTransport(pre=bad)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "blocked"
            with self.assertRaises(ValueError):
                run_one_paid_probe(
                    key=FAKE_KEY, output_dir=str(root), transport=fake
                )
            self.assertFalse(root.exists())
            self.assertEqual(fake.calls, [("GET", KEY_ENDPOINT)])

    def test_post_uncertainty_is_recorded_and_not_retried(self):
        fake = FakeTransport()
        fake.raise_on_post = True
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "uncertain"
            with self.assertRaises(ConnectionError):
                run_one_paid_probe(
                    key=FAKE_KEY, output_dir=str(root), transport=fake
                )
            self.assertEqual(fake.calls,
                             [("GET", KEY_ENDPOINT), ("POST", INFERENCE_ENDPOINT)])
            marker = json.loads((root / "attempt.json").read_text())
            self.assertTrue(marker["no_retry"])
            self.assertEqual(marker["state"], "POST_OUTCOME_UNKNOWN_UNTIL_RECEIPT")
            self.assertFalse((root / "receipt.json").exists())
            with self.assertRaises(FileExistsError):
                run_one_paid_probe(key=FAKE_KEY, output_dir=str(root), transport=fake)

    def test_missing_usage_is_not_mistaken_for_verified_receipt(self):
        reply = model_reply()
        del reply["usage"]["cost"]
        fake = FakeTransport(reply=reply)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "unverified"
            with self.assertRaises(ValueError):
                run_one_paid_probe(key=FAKE_KEY, output_dir=str(root), transport=fake)
            self.assertFalse((root / "receipt.json").exists())
            self.assertTrue((root / "attempt.json").exists())

    def test_model_fallback_after_charge_is_not_mistaken_for_success(self):
        response = model_reply()
        response["model"] = "unexpected/alternate-model"
        fake = FakeTransport(reply=response)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "unexpected-model"
            with self.assertRaisesRegex(ValueError, "model identity"):
                run_one_paid_probe(key=FAKE_KEY, output_dir=str(root), transport=fake)
            self.assertEqual(fake.calls, [
                ("GET", KEY_ENDPOINT), ("POST", INFERENCE_ENDPOINT),
            ])
            self.assertTrue((root / "attempt.json").exists())
            self.assertFalse((root / "receipt.json").exists())

    def test_unauthorized_keys_or_urls_rejected_without_network(self):
        with tempfile.TemporaryDirectory() as td:
            fake = FakeTransport()
            with self.assertRaises(ValueError):
                run_one_paid_probe(key="sk-random-not-openrouter",
                                   output_dir=str(Path(td) / "bad"), transport=fake)
            self.assertEqual(fake.calls, [])
        for args in [
            ("POST", KEY_ENDPOINT), ("GET", INFERENCE_ENDPOINT),
            ("GET", "https://evil.invalid/api/v1/key"),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                https_json(*args, FAKE_KEY)


if __name__ == "__main__":
    unittest.main()
