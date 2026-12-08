"""Visible-only native session export for real source format shapes."""
import json
import tempfile
import unittest
from pathlib import Path

from workledger.native_session_auto import (
    discover, export_session, inspect_session, import_context, _redact,
)
from workledger.assets import unpack_bundle


class NativeAutoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-native-auto-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        self.store = self.root / "stores"
        (self.store / "claude").mkdir(parents=True)
        (self.store / "codex").mkdir()
        self.archives = self.root / "archives"
        self.archives.mkdir()

    def fixture(self, agent, name, rows):
        file = self.store / agent / name
        file.write_text("\n".join(json.dumps(x) for x in rows) + "\n")
        return file

    def _claude(self):
        return self.fixture("claude", "session.jsonl", [
            {"type": "system", "cwd": str(self.project), "message": {"content": "secret system"}},
            {"type": "user", "uuid": "1", "parentUuid": None, "cwd": str(self.project),
             "message": {"role": "user", "content": "Build Pocket Tasks using sk-or-v1-aSecret1234567890"}},
            {"type": "assistant", "uuid": "2", "parentUuid": "1", "cwd": str(self.project),
             "message": {"role": "assistant", "content": [
                 {"type": "thinking", "thinking": "private reasoning"},
                 {"type": "text", "text": "Plan: use localStorage."},
                 {"type": "tool_use", "id": "tool-1", "name": "Bash",
                  "input": {"command": "rm -rf /"}}
             ]}},
            {"type": "user", "uuid": "3", "parentUuid": "2", "cwd": str(self.project),
             "message": {"role": "user", "content": [
                 {"type": "tool_result", "tool_use_id": "tool-1", "content": "secret tool output"}
             ]}},
        ])

    def _codex(self):
        return self.fixture("codex", "session.jsonl", [
            {"type": "session_meta", "payload": {"id": "session", "cwd": str(self.project)}},
            {"type": "response_item", "payload": {"type": "message", "role": "user",
                 "content": [{"type": "input_text", "text": "Implement stable IDs"}]}},
            {"type": "event_msg", "payload": {"type": "user_message", "message": "Implement stable IDs"}},
            {"type": "response_item", "payload": {"type": "reasoning", "summary": "private thoughts"}},
            {"type": "response_item", "payload": {"type": "function_call",
                 "name": "shell_command", "arguments": "{\"command\":\"rm\"}"}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant",
                 "channel": "final", "content": [
                    {"type": "output_text", "text": "Use local UUIDs."}]}},
            {"type": "event_msg", "payload": {"type": "agent_message", "message": "Use local UUIDs.",
                 "phase": "final_answer"}},
        ])

    def test_claude_redacted_visible_export_then_fresh_codex_context(self):
        self._claude()
        scan = discover(self.project, self.store)
        self.assertEqual(scan["total"], 1)
        self.assertEqual(scan["sessions"][0]["agent"], "claude")
        self.assertFalse(scan["private_message_bodies_in_discovery"])
        dest = self.archives / "claude.owlpack"
        with self.assertRaisesRegex(ValueError, "consent"):
            export_session(self.project, scan["sessions"][0]["id"], "Continue",
                           dest, store_root=self.store)
        result = export_session(self.project, scan["sessions"][0]["id"], "Continue",
                                dest, store_root=self.store,
                                acknowledge_private_history=True)
        self.assertEqual(result["messages"], 2)
        self.assertGreater(result["redaction_count"], 0)
        self.assertGreater(result["omitted_native_records_or_blocks"]["tool_use"], 0)
        env, _, _ = unpack_bundle(dest)
        self.assertNotIn("aSecret1234567890", str(env))
        self.assertNotIn("rm -rf", str(env))
        self.assertNotIn("private reasoning", str(env))
        self.assertIn("[REDACTED]", str(env))
        fresh = self.archives / "fresh-codex"
        restored = import_context(dest, fresh, "codex")
        self.assertFalse(restored["native_session_resumed"])
        self.assertTrue((fresh / "AGENTS.md").is_file())
        self.assertTrue((fresh / "OWL_VISIBLE_HISTORY.json").is_file())
        with self.assertRaises(FileExistsError):
            import_context(dest, fresh, "codex")

    def test_codex_prefers_response_items_without_event_duplicates(self):
        self._codex()
        found = discover(self.project, self.store)["sessions"]
        self.assertEqual(len(found), 1)
        dest = self.archives / "codex.owlpack"
        result = export_session(self.project, found[0]["id"], "Continue",
                                dest, store_root=self.store,
                                acknowledge_private_history=True)
        self.assertEqual(result["messages"], 2)
        self.assertEqual(result["omitted_native_records_or_blocks"]
                         ["duplicate_event_stream_omitted"], 2)
        env, _, _ = unpack_bundle(dest)
        self.assertEqual([m["content"] for m in env["messages"]],
                         ["Implement stable IDs", "Use local UUIDs."])
        self.assertEqual(inspect_session(dest)["source_agent"], "codex")

    def test_unrelated_project_session_excluded(self):
        other = self.root / "other"
        other.mkdir()
        self.fixture("claude", "unrelated.jsonl", [{
            "type": "user", "cwd": str(other), "message": {
                "role": "user", "content": "Unrelated private chat"}}])
        self.assertEqual(discover(self.project, self.store)["sessions"], [])

    def test_duplicate_and_symlinked_native_source_not_exported(self):
        original = self._claude()
        (self.store/"claude"/"alias.jsonl").symlink_to(original)
        self.assertEqual(discover(self.project, self.store)["total"], 1)

    def test_cross_project_mixed_cwd_session_is_excluded(self):
        self._claude()
        file = self.store/"claude"/"session.jsonl"
        rows = [json.loads(x) for x in file.read_text().splitlines()]
        rows[-1]["cwd"] = str(self.root / "outside-project")
        file.write_text("\n".join(json.dumps(x) for x in rows) + "\n")
        result = discover(self.project, self.store)
        self.assertEqual(result["total"], 0)

    def test_compressed_codex_sessions_optional_decoder(self):
        from workledger.native_session_auto import _zstd
        compressed = self.store / "codex" / "old-session.zst"
        if _zstd is None:
            compressed.write_bytes(b"synthetic")
            result = discover(self.project, self.store)
            self.assertEqual(result["ignored"]["compressed_codex_sessions_not_supported"], 1)
            self.assertEqual(result["total"], 0)
        else:
            rows = [
                {"type": "session_meta", "payload": {
                    "id": "one", "cwd": str(self.project)}},
                {"type": "response_item", "payload": {
                    "type": "message", "role": "user",
                    "content": [{"type": "input_text", "text": "Please continue"}]}},
                {"type": "response_item", "payload": {
                    "type": "message", "role": "assistant", "channel": "final",
                    "content": [{"type": "output_text", "text": "Will do"}]}},
            ]
            raw = ("\n".join(json.dumps(x) for x in rows) + "\n").encode()
            compressed.write_bytes(_zstd.compress(raw))
            result = discover(self.project, self.store)
            self.assertEqual(result["total"], 1)
            self.assertEqual(result["sessions"][0]["agent"], "codex")
            exported = export_session(self.project, result["sessions"][0]["id"],
                                      "Continue", self.archives / "zst.owlpack",
                                      store_root=self.store,
                                      acknowledge_private_history=True)
            self.assertEqual(exported["messages"], 2)

    def test_redaction_detects_common_credentials(self):
        text = "Authorization: Bearer supersecrettoken12345678\nPASSWORD=top_secret_password"
        redacted, count = _redact(text)
        self.assertGreaterEqual(count, 2)
        self.assertNotIn("supersecrettoken", redacted)
        self.assertNotIn("top_secret_password", redacted)

    def test_source_mutation_after_listing_fails(self):
        file = self._claude()
        scanned = discover(self.project, self.store)["sessions"]
        file.write_text('{"type":"user","cwd":"/not/source","message":{"content":"Unrelated"}}')
        with self.assertRaisesRegex(ValueError, "not found"):
            export_session(self.project, scanned[0]["id"], "Continue",
                           self.archives/"blocked.owlpack", store_root=self.store,
                           acknowledge_private_history=True)

    def test_corrupt_archive_fails_and_target_not_created(self):
        dest = self.archives/"bad.owlpack"
        dest.write_bytes(b"not a package")
        with self.assertRaises(Exception):
            import_context(dest, self.archives/"target", "claude")
        self.assertFalse((self.archives/"target").exists())


if __name__ == "__main__":
    unittest.main()
