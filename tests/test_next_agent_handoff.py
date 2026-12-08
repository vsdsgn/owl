"""Next-agent offline handoff tests with mocked first provider and real OWL archives."""
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from workledger.next_agent_handoff import prepare_next_agent, verify_next_agent
from workledger.openrouter_task_one_shot import run
from tests.test_openrouter_task_one_shot import BALANCE, ANSWER
from tests.test_openrouter_real_claude_one_shot import (
    fake_request, BALANCE as REAL_BALANCE, RESPONSE as REAL_RESPONSE,
)
from workledger.openrouter_real_claude_one_shot import (
    run as run_real_claude, verify_saved as verify_real_claude,
)
from workledger.portable import canonical


def synthetic_first_hop(directory):
    def transport(method, endpoint, key, data=None):
        if method == "GET":
            return BALANCE
        return ANSWER
    first = directory / "first-provider"
    run("sk-or-synthetic-test-key", first, transport,
        acknowledge_reasoning_loss=True)
    return first


class NextAgentHandoffTests(unittest.TestCase):
    def test_one_provider_response_becomes_another_provider_request(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = synthetic_first_hop(root)
            for provider, model in (
                ("anthropic", "claude-sonnet-4-5"),
                ("gemini", "gemini-2.5-flash"),
                ("openai", "gpt-5"),
                ("openrouter", "google/gemini-3.1-flash-lite"),
            ):
                with self.subTest(provider=provider):
                    dest = root / provider
                    res = prepare_next_agent(
                        first, dest, provider, model, "Review the last proposal.",
                        acknowledge_plaintext=True)
                    self.assertEqual(res["status"],
                                     "VERIFIED_SECOND_AGENT_REQUEST_OFFLINE")
                    self.assertEqual(res["preserved_messages"], 4)
                    self.assertEqual(res["request_messages"], 5)
                    self.assertFalse(res["native_session_resumed"])
                    self.assertFalse(res["provider_authenticity_verified"])
                    self.assertEqual(res, verify_next_agent(dest))
                    self.assertEqual(dest.stat().st_mode & 0o077, 0)
                    self.assertEqual((dest/"request.json").stat().st_mode & 0o077, 0)
                    body = json.loads((dest/"request.json").read_text())
                    messages = body.get("messages", body.get("contents"))
                    self.assertEqual(len(messages), 5)
                    if provider == "gemini":
                        self.assertEqual(messages[-2]["role"], "model")
                        self.assertIn("Review the last proposal.",
                                      messages[-1]["parts"][0]["text"])
                    else:
                        self.assertEqual(messages[-2]["role"], "assistant")
                        self.assertIn("Review the last proposal.",
                                      messages[-1]["content"])
                    self.assertNotIn("sk-or-synthetic-test-key",
                                     (dest/"receipt.json").read_text())

    def test_full_fourteen_turn_provider_evidence_feeds_next_agent(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            request, checksum = fake_request()
            def transport(method, url, key, body=None):
                return REAL_BALANCE if method == "GET" else REAL_RESPONSE
            first = root / "fourteen"
            run_real_claude("sk-or-test", request, first, transport,
                            expected_sha256=checksum)
            dest = root / "next"
            # This fixture uses a synthetic SHA instead of the pinned SHA of
            # the actual 14-turn Claude session; verify it with that same SHA.
            def verify_fixture(directory):
                return verify_real_claude(directory, checksum)
            with patch("workledger.next_agent_handoff.verify_real_claude",
                       side_effect=verify_fixture):
                res = prepare_next_agent(
                    first, dest, "anthropic", "claude-sonnet-4-5",
                    "Review preserved real task history.",
                    acknowledge_plaintext=True)
                self.assertEqual(res["preserved_messages"], 16)
                self.assertEqual(res["request_messages"], 17)
                self.assertEqual(res, verify_next_agent(dest))
            receipt = json.loads((dest/"receipt.json").read_text())
            self.assertEqual(
                receipt["first_hop_kind"],
                "owl-real-claude-openrouter-one-shot-1")
            self.assertEqual(
                receipt["first_hop_verification_status"],
                "VERIFIED_OFFLINE_PROVIDER_EVIDENCE")

    def test_route_cli_second_agent_entrypoints(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = synthetic_first_hop(root)
            out = root / "cli-output"
            base = [sys.executable, "-m", "workledger.route_cli"]
            created = subprocess.run(
                base + ["prepare-next-agent", str(first), str(out),
                        "--provider", "anthropic",
                        "--model", "claude-sonnet-4-5",
                        "--goal", "Review the proposal.",
                        "--acknowledge-plaintext"],
                capture_output=True, text=True, check=True)
            checked = subprocess.run(
                base + ["verify-next-agent", str(out)],
                capture_output=True, text=True, check=True)
            self.assertEqual(
                json.loads(created.stdout)["status"],
                "VERIFIED_SECOND_AGENT_REQUEST_OFFLINE")
            self.assertEqual(json.loads(created.stdout), json.loads(checked.stdout))
            self.assertNotIn("SYNTHETIC_HIDDEN", created.stdout + checked.stdout)

    def test_explicit_acknowledgement_before_any_source_read(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            out = root / "not-created"
            with self.assertRaisesRegex(ValueError, "acknowledgement"):
                prepare_next_agent(root/"missing", out, "anthropic", "model",
                                   "Review.")
            self.assertFalse(out.exists())

    def test_modified_second_request_is_rejected_even_with_ready_recomputed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = synthetic_first_hop(root)
            dest = root / "second"
            prepare_next_agent(first, dest, "anthropic", "claude-sonnet-4-5",
                               "Review", acknowledge_plaintext=True)
            request = dest / "request.json"
            changed = json.loads(request.read_text())
            changed["messages"][0]["content"] = "INJECTED"
            request.write_bytes(canonical(changed))
            ready = dest/"READY.json"
            ready_data = json.loads(ready.read_text())
            from workledger.portable import digest
            ready_data["files"]["request.json"] = digest(request.read_bytes())
            ready.write_bytes(canonical(ready_data))
            with self.assertRaisesRegex(ValueError, "differs"):
                verify_next_agent(dest)

    def test_unexpected_files_and_symlinks_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = synthetic_first_hop(root)
            dest = root / "second"
            prepare_next_agent(first, dest, "openrouter", "google/gemini-3.1-flash-lite",
                               "Review", acknowledge_plaintext=True)
            added = dest / "unexpected.txt"
            added.write_text("x")
            with self.assertRaisesRegex(ValueError, "inventory"):
                verify_next_agent(dest)
            added.unlink()
            original = dest / "request.json"
            new = root / "safe-copy"
            new.write_bytes(original.read_bytes())
            original.unlink()
            original.symlink_to(new)
            with self.assertRaisesRegex(ValueError, "unsafe"):
                verify_next_agent(dest)

    def test_second_hop_always_requires_new_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = synthetic_first_hop(root)
            dest = root / "second"
            prepare_next_agent(first, dest, "openai", "gpt-5", "Review",
                               acknowledge_plaintext=True)
            with self.assertRaises(ValueError):
                prepare_next_agent(first, dest, "openai", "gpt-5", "Review",
                                   acknowledge_plaintext=True)


if __name__ == "__main__":
    unittest.main()
