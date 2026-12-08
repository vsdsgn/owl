"""End-user OWL executable acceptance tests: offline, no credentials."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from workledger.assets import pack_bundle
from workledger.mvp_cli import SYNTHETIC
from workledger.public_cli import doctor, formats, inspect, main


class PublicCLITests(unittest.TestCase):
    def _run(self, args):
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            code = main(args)
        return code, output.getvalue(), error.getvalue()

    def test_doctor_is_offline_and_covers_four_providers(self):
        health = doctor()
        self.assertEqual(health["status"], "READY_OFFLINE_TEXT_MVP")
        self.assertEqual(health["network_calls"], 0)
        self.assertEqual(len(health["destinations_tested"]), 4)
        self.assertFalse(health["api_key_required"])

    def test_formats_advertises_restricted_text_not_universal_native(self):
        result = formats()
        self.assertEqual(len(result["sources"]), 9)
        self.assertEqual(len(result["destinations"]), 4)
        self.assertFalse(result["policy"]["native_agent_session_resume"])
        self.assertFalse(result["policy"]["paid_provider_calls"])
        self.assertEqual(result["policy"]["loss_default"], "reject")

    def test_demo_verify_inspect_with_no_private_content_echo(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "demo")
            args = ["demo", path, "--to", "openrouter",
                    "--model", "google/gemini-3.1-flash-lite"]
            status, out, error = self._run(args)
            self.assertEqual(status, 0, error)
            self.assertEqual(json.loads(out)["status"], "VERIFIED_OFFLINE_MVP")
            status, verify, error = self._run(["verify", path])
            self.assertEqual(status, 0, error)
            self.assertEqual(json.loads(verify), json.loads(out))
            status, summary, error = self._run(["inspect", path])
            self.assertEqual(status, 0, error)
            self.assertFalse(json.loads(summary)["message_text_returned"])
            self.assertNotIn("Synthetic example", summary)
            self.assertNotIn("sk-or-", summary)
            self.assertEqual(len(json.loads(summary)["artifacts"]), 4)
            status, out, error = self._run(args)
            self.assertEqual(status, 2)
            self.assertEqual(out, "")
            self.assertIn("new directory", error)
            self.assertEqual(json.loads(verify), json.loads(
                self._run(["verify", path])[1]))

    def test_convert_selected_owl_export_without_network_or_tools(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "conversation.owlpack"
            pack_bundle(SYNTHETIC, {}, source)
            dest = root / "output"
            status, out, error = self._run([
                "convert", "--from", "owlpack", "--input", str(source),
                "--goal", SYNTHETIC["goal"], "--to", "anthropic",
                "--model", "claude-sonnet-4-5", "--output", str(dest),
            ])
            self.assertEqual(status, 0, error)
            self.assertEqual(json.loads(out)["messages"], 2)
            self.assertTrue((dest / "handoff.owlroute").exists())
            self.assertEqual(json.loads(self._run(
                ["verify", str(dest)])[1])["network_calls"], 0)

    def test_live_requires_key_and_consent_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "synthetic"
            self.assertEqual(self._run([
                "demo", str(target), "--to", "openrouter",
                "--model", "google/gemini-3.1-flash-lite",
            ])[0], 0)
            status, out, error = self._run([
                "live", str(target), "--output", str(root / "paid"),
                "--confirm-paid", "--acknowledge-context",
                "--acknowledge-reasoning-loss",
            ])
            self.assertEqual(status, 2)
            self.assertEqual(out, "")
            self.assertIn("key", error)
            self.assertFalse((root / "paid").exists())

    def test_wrong_goal_rejected_without_creating_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "conversation.owlpack"
            pack_bundle(SYNTHETIC, {}, source)
            dest = root / "invalid"
            status, _, error = self._run([
                "convert", "--from", "owlpack", "--input", str(source),
                "--goal", "Alter original goal", "--to", "anthropic",
                "--model", "claude-sonnet-4-5", "--output", str(dest),
            ])
            self.assertEqual(status, 2)
            self.assertIn("goal mismatch", error)
            self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
