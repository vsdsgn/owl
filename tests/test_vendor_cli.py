"""Cross-process offline vendor CLI acceptance tests; synthetic data only."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class VendorCliTests(unittest.TestCase):
    def run_cli(self, *args, check=True):
        return subprocess.run(
            [sys.executable, "-m", "workledger.vendor_cli", *map(str, args)],
            capture_output=True, text=True, check=check
        )

    def make_envelope(self, root):
        path = root / "source.json"
        path.write_text(json.dumps({
            "schema": "owl-context-envelope-1",
            "goal": "Continue synthetic task",
            "source": "offline-fixture",
            "messages": [{"role": "user", "content": "Hello"}],
            "tool_events": [], "attachments": [],
        }), encoding="utf-8")
        return path

    def test_cli_build_accept_and_resume_another_vendor(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = self.make_envelope(root)
            request = root / "openai-request.json"
            output = self.run_cli("build", source, "openai", "gpt-4.1-mini",
                                  request, "--max-output-tokens", "64")
            self.assertIn("offline-request-built", output.stdout)
            body = json.loads(request.read_text())
            self.assertFalse(body["network_permitted"])
            self.assertEqual(body["body"]["max_completion_tokens"], 64)
            response = root / "mock-response.json"
            response.write_text(json.dumps({
                "choices": [{"finish_reason": "stop",
                             "message": {"role": "assistant", "content": "Mock answer"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3}
            }), encoding="utf-8")
            restored = root / "restored"
            output = self.run_cli("accept", source, "openai", response, restored)
            self.assertIn("supplied-response-unverified", output.stdout)
            receipt = json.loads((restored / "receipt.json").read_text())
            self.assertEqual(receipt["provenance"], "supplied-response-unverified")
            self.assertEqual(os.stat(restored / "receipt.json").st_mode & 0o077, 0)
            self.assertEqual(os.stat(restored).st_mode & 0o077, 0)
            next_request = root / "anthropic-request.json"
            self.run_cli("build", restored / "envelope.json", "anthropic",
                         "claude-sonnet-4-5", next_request)
            next_body = json.loads(next_request.read_text())["body"]
            self.assertEqual(next_body["messages"][-2]["content"], "Mock answer")
            self.assertEqual(next_body["messages"][-1]["role"], "user")
            self.assertEqual(json.loads(source.read_text())["messages"][-1]["content"], "Hello")

    def test_cli_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = self.make_envelope(root)
            target = root / "request.json"
            target.write_text("keep this")
            result = self.run_cli("build", source, "gemini", "gemini-2.5-flash",
                                  target, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_text(), "keep this")

    def test_cli_rejects_bad_response_without_output(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = self.make_envelope(root)
            response = root / "bad.json"
            response.write_text(json.dumps({"content": [{"type": "tool_use"}],
                                            "stop_reason": "tool_use"}))
            target = root / "new-output"
            result = self.run_cli("accept", source, "anthropic", response,
                                  target, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(target.exists())

    def test_cli_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "duplicate.json"
            source.write_text('{"schema":"owl-context-envelope-1","schema":"bad"}')
            target = root / "request.json"
            result = self.run_cli("build", source, "openai", "gpt-4.1-mini",
                                  target, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
