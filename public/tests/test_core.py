"""Independent smoke and security tests for the curated public core."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from workledger.assets import pack_bundle
from workledger.chatgpt_import import audit_conversation
from workledger.mvp_cli import SYNTHETIC, verify_mvp
from workledger.public_cli import doctor, formats, inspect, main
from workledger.vendor_requests import build_request, append_supplied_response


class PublicCoreTests(unittest.TestCase):
    def test_doctor_checks_all_four_offline_targets(self):
        result = doctor()
        self.assertEqual(result["status"], "READY_OFFLINE_TEXT_MVP")
        self.assertEqual(set(result["destinations_tested"]),
                         {"openai", "openrouter", "anthropic", "gemini"})
        self.assertEqual(result["network_calls"], 0)

    def test_formats_do_not_claim_native_migration(self):
        result = formats()
        self.assertEqual(len(result["sources"]), 9)
        self.assertFalse(result["policy"]["native_agent_session_resume"])

    def test_demo_roundtrip_and_inspect_no_text(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d)/"demo"
            self.assertEqual(main(["demo", str(target),
                                   "--to", "anthropic",
                                   "--model", "claude-sonnet-4-5"]), 0)
            self.assertEqual(verify_mvp(target)["status"], "VERIFIED_OFFLINE_MVP")
            self.assertFalse(inspect(target)["message_text_returned"])
            self.assertTrue((target/"handoff.owlroute").exists())
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            with self.assertRaises(ValueError):
                from workledger.mvp_cli import demo_mvp
                demo_mvp(target, "anthropic", "claude-sonnet-4-5")

    def test_rejects_goal_change_during_text_conversion(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            source = path/"source.owlpack"
            pack_bundle(SYNTHETIC, {}, source)
            from workledger.mvp_cli import prepare_mvp
            with self.assertRaisesRegex(ValueError, "goal mismatch"):
                prepare_mvp("owlpack", source, "wrong goal", "openai",
                            "gpt-4.1-mini", path/"invalid")
            self.assertFalse((path/"invalid").exists())

    def test_import_tool_recipient_rejected(self):
        m = {"author": {"role": "assistant"}, "recipient": "python",
             "content": {"content_type": "text", "parts": ["print(1)"]}}
        conversation = [{"conversation_id": "sample", "current_node": "n",
                         "mapping": {"n": {"parent": None, "message": m}}}]
        report = audit_conversation(conversation, "sample")
        self.assertFalse(report["selected_text_importable"])

    def test_batch_official_conversation_id_alias(self):
        from workledger.chatgpt_batch import import_batch
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / "chatgpt.json"
            source.write_text(json.dumps([{
                "conversation_id": "synthetic-official",
                "current_node": "n",
                "mapping": {"n": {"parent": None, "message": {
                    "author": {"role": "user"},
                    "content": {"content_type": "text",
                                "parts": ["Synthetic safe content"]},
                }}},
            }]))
            result = import_batch(source, root / "out")
            self.assertEqual(result["imported_count"], 1)

    def test_provider_goal_materialization_exactly_matches_request(self):
        envelope = copy.deepcopy(SYNTHETIC)
        envelope["messages"] = [{"role": "user", "content": "Existing user turn"}]
        wire = build_request(envelope, "openrouter", "test-model")
        response = {"choices": [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": "SYNTHETIC_REPLY"}}]}
        appended = append_supplied_response(envelope, "openrouter", response)
        self.assertEqual(appended["envelope"]["messages"][-2],
                         wire["body"]["messages"][-1])
        self.assertEqual(len(appended["envelope"]["messages"]), 2)


if __name__ == "__main__":
    unittest.main()
