"""No-network acceptance for the opt-in public provider adapter."""
import json
import tempfile
import unittest
from pathlib import Path

from workledger.assets import pack_bundle, unpack_bundle
from workledger.mvp_cli import demo_mvp, prepare_mvp
from workledger.public_live import run_one, verify_saved
from workledger.public_transport import KEY_URL, CHAT_URL


MODEL = "google/gemini-3.1-flash-lite"
KEY = "sk-or-synthetic-fixture-not-a-real-key"


class PublicLiveTests(unittest.TestCase):
    def mock(self, *, cap=1.0, reasoning=False, fail=False):
        calls = []
        def transport(method, endpoint, key, body=None):
            self.assertEqual(key, KEY)
            calls.append((method, endpoint))
            if method == "GET":
                self.assertEqual(endpoint, KEY_URL)
                return {"data": {"limit": cap, "limit_remaining": .9,
                                 "is_management_key": False,
                                 "is_provisioning_key": False,
                                 "include_byok_in_limit": True,
                                 "limit_reset": "monthly"}}
            self.assertEqual((method, endpoint), ("POST", CHAT_URL))
            self.assertEqual(body["model"], MODEL)
            self.assertEqual(body["tool_choice"], "none")
            self.assertEqual(body["stream"], False)
            if fail:
                raise TimeoutError("synthetic ambiguous provider response")
            message = {"role": "assistant", "content": "SYNTHETIC_MODEL_REPLY"}
            if reasoning:
                message["reasoning_details"] = [{"text": "NONTRANSFERRED"}]
            return {
                "id": "synthetic-only", "model": MODEL,
                "choices": [{"finish_reason": "stop", "message": message}],
                "usage": {"cost": .0006, "prompt_tokens": 72,
                          "completion_tokens": 21},
            }
        return calls, transport

    def _prepare(self, root, *, goal=None):
        target = root / "input"
        if goal is None:
            demo_mvp(target, "openrouter", MODEL)
        else:
            envelope = {
                "schema": "owl-context-envelope-1",
                "source": "synthetic-user-final",
                "goal": goal,
                "messages": [{"role": "user", "content": "Original user text"}],
                "tool_events": [], "attachments": [],
            }
            source = root / "source.owlpack"
            pack_bundle(envelope, {}, source)
            prepare_mvp("owlpack", source, goal, "openrouter", MODEL, target)
        return target

    def _run(self, inp, out, transport):
        return run_one(
            inp, out, KEY, transport=transport, confirm_paid=True,
            acknowledge_context=True, acknowledge_reasoning_loss=True,
            max_key_cap_usd=1)

    def test_one_model_call_and_independent_archive_verification(self):
        calls, transport = self.mock(reasoning=True)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            inp = self._prepare(root)
            out = root / "evidence"
            result = self._run(inp, out, transport)
            self.assertEqual(result["status"],
                             "VERIFIED_ONE_LIVE_OPENROUTER_TEXT_HANDOFF")
            self.assertEqual(result["input_messages"], 2)
            self.assertEqual(result["output_messages"], 4)
            self.assertEqual(result["reasoning_fields_dropped"],
                             ["reasoning_details"])
            self.assertEqual(calls, [("GET", KEY_URL), ("POST", CHAT_URL)])
            self.assertEqual(result, verify_saved(out))
            self.assertEqual(out.stat().st_mode & 0o077, 0)
            self.assertNotIn(KEY, (out / "receipt.json").read_text())
            with self.assertRaises(ValueError):
                self._run(inp, out, transport)
            self.assertEqual(len(calls), 2)

    def test_last_user_turn_preserves_transmitted_goal(self):
        calls, transport = self.mock()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            inp = self._prepare(root, goal="Review synthetic task")
            out = root / "out"
            result = self._run(inp, out, transport)
            self.assertEqual(result["input_messages"], 1)
            self.assertEqual(result["output_messages"], 2)
            returned, _, _ = unpack_bundle(out / "returned.owlpack")
            self.assertIn("Continue this OWL task:", returned["messages"][0]["content"])
            self.assertEqual(calls, [("GET", KEY_URL), ("POST", CHAT_URL)])

    def test_provider_side_cap_rejection_has_no_paid_post(self):
        calls, transport = self.mock(cap=50)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            inp = self._prepare(root)
            out = root / "never"
            with self.assertRaisesRegex(ValueError, "limit"):
                self._run(inp, out, transport)
            self.assertEqual(calls, [("GET", KEY_URL)])
            self.assertFalse(out.exists())

    def test_explicit_three_acknowledgements_required_before_get(self):
        calls, transport = self.mock()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            inp = self._prepare(root)
            for kwargs in ({}, {"confirm_paid": True},
                           {"confirm_paid": True, "acknowledge_context": True}):
                with self.assertRaises(ValueError):
                    run_one(inp, root / "output", KEY, transport, **kwargs)
            self.assertEqual(calls, [])
            self.assertFalse((root / "output").exists())

    def test_ambiguous_post_does_not_retry(self):
        calls, transport = self.mock(fail=True)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            inp = self._prepare(root)
            out = root / "out"
            with self.assertRaises(TimeoutError):
                self._run(inp, out, transport)
            self.assertTrue((out / "attempt.json").is_file())
            self.assertFalse((out / "receipt.json").exists())
            with self.assertRaises(ValueError):
                verify_saved(out)
            with self.assertRaises(ValueError):
                self._run(inp, out, transport)
            self.assertEqual(calls, [("GET", KEY_URL), ("POST", CHAT_URL)])

    def test_cost_tamper_rejected_even_with_receipt_rewrite(self):
        _, transport = self.mock()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            inp = self._prepare(root)
            out = root / "out"
            self._run(inp, out, transport)
            receipt_path = out / "receipt.json"
            receipt = json.loads(receipt_path.read_text())
            receipt["provider_reported_cost_usd"] += .02
            receipt_path.write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError, "cost"):
                verify_saved(out)


if __name__ == "__main__":
    unittest.main()
