"""No-network, privacy-first OWL tool evidence -> OpenRouter 14+ turn request."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_text_handoff import fixture
from workledger.assets import pack_bundle
from workledger.openrouter_private_history import (
    MAX_TOKENS, prepare_request, verify_request,
)
from workledger.text_handoff import export_text_handoff


class OpenRouterPrivateHistoryTests(unittest.TestCase):
    def _source(self, root):
        raw = root / "claude-like.owlpack"
        pack_bundle(fixture(), {}, raw)
        output = root / "text-projection"
        export_text_handoff(raw, output, acknowledge_tool_loss=True)
        return output

    def test_consent_required_before_source_read(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for flags in (
                {}, {"acknowledge_plaintext": True},
                {"acknowledge_tool_loss": True},
            ):
                with self.subTest(flags=flags):
                    target = root / "must-not-create"
                    with self.assertRaisesRegex(ValueError, "explicit"):
                        prepare_request(root/"MISSING", target, **flags)
                    self.assertFalse(target.exists())

    def test_request_preserves_history_and_explicit_tool_loss(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = self._source(root)
            target = root / "provider-ready"
            result = prepare_request(source, target,
                                     acknowledge_plaintext=True,
                                     acknowledge_tool_loss=True)
            self.assertEqual(result["status"], "VERIFIED_PRIVATE_REQUEST_OFFLINE")
            self.assertEqual(result["source_messages"], 2)
            self.assertEqual(result["tool_records_not_transferred"], 1)
            self.assertEqual(result["network_calls"], 0)
            self.assertFalse(result["public_upload_permitted"])
            self.assertEqual(result, verify_request(target))
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            self.assertTrue(all(
                p.stat().st_mode & 0o077 == 0 for p in target.rglob("*")))
            request = json.loads((target/"request.json").read_text())
            self.assertEqual(request["max_tokens"], MAX_TOKENS)
            self.assertEqual(request["tool_choice"], "none")
            self.assertEqual(request["messages"][0]["content"],
                             fixture()["messages"][0]["content"])
            self.assertEqual(request["messages"][1]["content"],
                             fixture()["messages"][1]["content"])
            self.assertEqual(request["messages"][2]["role"], "user")
            self.assertIn(fixture()["goal"], request["messages"][2]["content"])
            loss = json.loads((target/"receipt.json").read_text())
            self.assertFalse(loss["provider_request_sent"])
            self.assertFalse(loss["native_session_resumed"])
            self.assertFalse(loss["network_permitted"])
            self.assertFalse(loss["provider_response_received"])
            self.assertFalse(loss["tool_replay_permitted"])
            with self.assertRaises(ValueError):
                prepare_request(source, target,
                                acknowledge_plaintext=True,
                                acknowledge_tool_loss=True)

    def test_entrypoint_offline_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = self._source(root)
            target = root/"cli-request"
            base = [sys.executable, "-m", "workledger.route_cli"]
            generated = subprocess.run(
                base + ["prepare-owl-to-openrouter", str(source), str(target),
                        "--acknowledge-plaintext", "--acknowledge-tool-loss"],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(generated.stdout)["source_messages"], 2)
            checked = subprocess.run(
                base + ["verify-owl-to-openrouter", str(target)],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(checked.stdout)["network_calls"], 0)
            self.assertNotIn("SYNTHETIC_PRIVATE_OWL_TASK",
                             generated.stdout + checked.stdout)

    def test_tamper_rejects_even_when_ready_digest_recomputed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = self._source(root)
            target = root/"private-request"
            prepare_request(source, target, acknowledge_plaintext=True,
                            acknowledge_tool_loss=True)
            file = target/"request.json"
            altered = json.loads(file.read_text())
            altered["messages"][1]["content"] = "SYNTHETIC_FORGED_ANSWER"
            file.write_text(json.dumps(altered))
            ready_path = target/"READY.json"
            ready = json.loads(ready_path.read_text())
            import hashlib
            ready["files"]["request.json"] = hashlib.sha256(file.read_bytes()).hexdigest()
            ready_path.write_text(json.dumps(ready))
            with self.assertRaisesRegex(ValueError, "request changed"):
                verify_request(target)

    def test_symlink_and_extra_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = self._source(root)
            target = root/"private-request"
            prepare_request(source, target, acknowledge_plaintext=True,
                            acknowledge_tool_loss=True)
            extra = target/"extraneous"
            extra.write_text("SYNTHETIC")
            with self.assertRaisesRegex(ValueError, "inventory"):
                verify_request(target)
            extra.unlink()
            target_path = target/"request.json"
            safe_copy = root/"safe-copy"
            safe_copy.write_bytes(target_path.read_bytes())
            target_path.unlink()
            target_path.symlink_to(safe_copy)
            with self.assertRaises(ValueError):
                verify_request(target)


if __name__ == "__main__":
    unittest.main()
