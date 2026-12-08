"""Synthetic tests for explicit source project -> provider request context."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from workledger.bridge import verify_prepared
from workledger.project_source_bridge import prepare_route, verify_route
from workledger.portable import digest


class ProjectSourceBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="owl-project-source-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / "source"
        (self.source / "artifacts").mkdir(parents=True)
        self.seed = json.dumps({
            "project": "Pocket Tasks",
            "acceptance": ["stable task IDs", "idempotent completion", "no network"],
        }, sort_keys=True)
        (self.source / "CLAUDE.md").write_text("# Agent context\nNever use secrets.\n")
        (self.source / "README.md").write_text("Offline Pocket Tasks.\n")
        (self.source / "artifacts/claude_seed.json").write_text(self.seed)
        self.paths = ["CLAUDE.md", "README.md", "artifacts/claude_seed.json"]

    def _prepare(self, provider="gemini", name="route"):
        path = self.base / name
        result = prepare_route(
            self.source, self.paths, "artifacts/claude_seed.json",
            "Preserve all requirements.", provider,
            {"gemini": "gemini-test", "openai": "gpt-test",
             "openrouter": "model/test", "anthropic": "claude-test"}[provider], path)
        return path, result

    def test_all_four_provider_requests_include_exact_source_text(self):
        for provider in ("gemini", "anthropic", "openai", "openrouter"):
            with self.subTest(provider=provider):
                path, result = self._prepare(provider, provider)
                self.assertEqual(result["status"], "VERIFIED_PROJECT_SOURCE_IN_DESTINATION_REQUEST")
                self.assertEqual(result["file_count"], 3)
                self.assertEqual(result["source_sha256"], digest(self.seed.encode()))
                self.assertFalse(result["network_permitted"])
                self.assertFalse(result["native_agent_migrated"])
                env, report, body = verify_prepared(path / "provider-request")
                encoded = env["messages"][0]["content"].split("\n", 1)[1]
                selected = json.loads(encoded)
                self.assertEqual(next(row["text"] for row in selected["selected_files"] if row["path"] == "artifacts/claude_seed.json"), self.seed)
                self.assertEqual(report["provider"], provider)
                self.assertEqual(body["provider"], provider)
                self.assertEqual(verify_route(path), result)
                self.assertFalse(any(part.name.startswith(".env") for part in path.rglob("*")))

    def test_offline_gemini_response_to_openai_keeps_source_context(self):
        from workledger.bridge import accept, prepare, verify_accepted
        first, _ = self._prepare("gemini", "first")
        supplied = self.base / "gemini-response.json"
        supplied.write_text(json.dumps({"candidates": [{
            "finishReason": "STOP",
            "content": {"role": "model", "parts": [{"text": "Synthetic Gemini response: reviewed stable IDs."}]},
        }]}))
        accepted = self.base / "gemini-accepted"
        accept(first / "provider-request", supplied, accepted)
        new_context, receipt = verify_accepted(accepted)
        self.assertTrue(any("Synthetic Gemini response" in m["content"]
                            for m in new_context["messages"]))
        second = self.base / "openai-prepared"
        prepare(accepted / "context.owlpack", "openai", "gpt-test", second)
        context, report, request = verify_prepared(second)
        self.assertEqual(context, new_context)
        self.assertEqual(report["provider"], "openai")
        self.assertTrue(any("Synthetic Gemini response" in m["content"]
                            for m in request["body"]["messages"]))
        embedded = context["messages"][0]["content"].split("\n", 1)[1]
        data, end = json.JSONDecoder().raw_decode(embedded)
        self.assertIn("Continue this OWL task:", embedded[end:])
        self.assertEqual(next(x["text"] for x in data["selected_files"]
                              if x["path"] == "artifacts/claude_seed.json"),
                         self.seed)

    def test_all_sixteen_two_hop_routes_preserve_source_files_and_response(self):
        from workledger.bridge import accept, verify_accepted, prepare
        from workledger.portable import canonical
        from workledger.project_source_bridge import _request_text
        providers = ("gemini", "anthropic", "openai", "openrouter")
        for source_provider in providers:
            original, _ = self._prepare(source_provider, "source-" + source_provider)
            source_env, _, _ = verify_prepared(original / "provider-request")
            original_context = source_env["messages"][0]["content"]
            text = "Offline fixture response by " + source_provider
            if source_provider in ("openai", "openrouter"):
                payload = {"choices": [{"finish_reason": "stop", "message": {
                    "role": "assistant", "content": text}}]}
            elif source_provider == "anthropic":
                payload = {"content": [{"type": "text", "text": text}],
                           "stop_reason": "end_turn"}
            else:
                payload = {"candidates": [{"finishReason": "STOP", "content": {
                    "role": "model", "parts": [{"text": text}]}}]}
            reply = self.base / ("reply-" + source_provider + ".json")
            reply.write_bytes(canonical(payload))
            accepted = self.base / ("accepted-" + source_provider)
            accept(original / "provider-request", reply, accepted)
            output, receipt = verify_accepted(accepted)
            self.assertFalse(receipt["origin_authenticated"])
            self.assertEqual(output["messages"][-1]["content"], text)
            self.assertIn(original_context, output["messages"][0]["content"])
            for dest_provider in providers:
                with self.subTest(first=source_provider, second=dest_provider):
                    next_dir = self.base / ("next-" + source_provider + "-" + dest_provider)
                    prepare(accepted / "context.owlpack", dest_provider,
                            {"gemini": "gemini-test", "anthropic": "claude-test", "openai": "gpt-test", "openrouter": "fixture/test"}[dest_provider], next_dir)
                    new_env, _, request = verify_prepared(next_dir)
                    self.assertEqual(new_env["messages"][0]["content"],
                                     output["messages"][0]["content"])
                    self.assertIn(original_context, _request_text(request))
                    if dest_provider == "gemini":
                        assistant = [
                            part["text"] for msg in request["body"]["contents"]
                            if msg["role"] == "model" for part in msg["parts"]]
                    else:
                        assistant = [
                            turn["content"] for turn in request["body"]["messages"]
                            if turn["role"] == "assistant"]
                    self.assertEqual(assistant[-1], text)

    def test_changed_source_file_after_capture_does_not_mutate_archive(self):
        path, original = self._prepare()
        (self.source / "artifacts/claude_seed.json").write_text('{"changed":true}')
        self.assertEqual(verify_route(path), original)

    def test_missing_source_selection_rejected_without_partial_publish(self):
        out = self.base / "failed"
        with self.assertRaisesRegex(ValueError, "explicitly selected"):
            prepare_route(self.source, self.paths, "missing.json", "Continue",
                          "gemini", "fixture", out)
        self.assertFalse(out.exists())

    def test_tampered_request_detected(self):
        path, _ = self._prepare()
        request = path / "provider-request/request.json"
        request.write_bytes(request.read_bytes().replace(b"stable task IDs",
                                                         b"unstable task ID"))
        with self.assertRaises(ValueError):
            verify_route(path)

    def test_tampered_context_archive_detected(self):
        path, _ = self._prepare()
        archive = path / "source.owlpack"
        archive.write_bytes(archive.read_bytes() + b"tamper")
        with self.assertRaisesRegex(ValueError, "archive was altered"):
            verify_route(path)

    def test_changed_receipt_detected(self):
        path, _ = self._prepare()
        file = path / "receipt.json"
        receipt = json.loads(file.read_text())
        receipt["provider_calls"] = 1
        file.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "receipt invalid"):
            verify_route(path)

    def test_unsupported_binary_and_oversize_fail_closed(self):
        binary = self.source / "artifacts/binary.bin"
        binary.write_bytes(b"abc\x00def")
        with self.assertRaisesRegex(ValueError, "nontext"):
            prepare_route(self.source, self.paths + ["artifacts/binary.bin"],
                          "artifacts/claude_seed.json", "Continue",
                          "gemini", "fixture", self.base / "binary")
        binary.write_bytes(b"x" * 17000)
        with self.assertRaisesRegex(ValueError, "oversized"):
            prepare_route(self.source, self.paths + ["artifacts/binary.bin"],
                          "artifacts/claude_seed.json", "Continue",
                          "gemini", "fixture", self.base / "large")

    def test_credentials_fail_closed_and_no_overwrite(self):
        (self.source / ".env.example").write_text("OPENROUTER_API_KEY=real-secret\n")
        with self.assertRaisesRegex(ValueError, "nonempty credential"):
            prepare_route(self.source, self.paths + [".env.example"],
                          "artifacts/claude_seed.json", "Continue",
                          "gemini", "fixture", self.base / "secret")
        path, _ = self._prepare()
        with self.assertRaises(FileExistsError):
            prepare_route(self.source, self.paths, "artifacts/claude_seed.json",
                          "Continue", "gemini", "fixture", path)
        self.assertEqual(verify_route(path)["file_count"], 3)

    def test_symlinked_selected_file_rejected(self):
        external = self.base / "outside.txt"
        external.write_text("secret")
        (self.source / "artifacts/link.txt").symlink_to(external)
        with self.assertRaises(ValueError):
            prepare_route(self.source, self.paths + ["artifacts/link.txt"],
                          "artifacts/claude_seed.json", "Continue",
                          "openai", "fixture", self.base / "link")

    def test_project_contains_static_configs_without_activating_them(self):
        (self.source / "config").mkdir()
        (self.source / "config/automations.json").write_text(
            '{"schedule":"weekly","enabled":false}\n')
        (self.source / "Dockerfile").write_text("FROM scratch\n")
        path = self.base / "configs"
        result = prepare_route(
            self.source, self.paths + ["config/automations.json", "Dockerfile"],
            "artifacts/claude_seed.json", "Continue", "anthropic", "fixture", path)
        self.assertEqual(result["file_count"], 5)
        receipt = json.loads((path / "receipt.json").read_text())
        self.assertEqual(receipt["capabilities"]["automation_config_files"], 1)
        self.assertEqual(receipt["capabilities"]["deployment_config_files"], 1)
        self.assertFalse(result["tools_replayed"])
        self.assertTrue((path / "project.zip").exists())

if __name__ == "__main__":
    unittest.main()
