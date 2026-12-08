"""Automatic static project + opt-in redacted native session unified transfer."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.unified_transfer import (
    export_transfer, verify_transfer, import_transfer, _verify_import
)
from workledger.assets import unpack_bundle


class UnifiedTransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-transfer-auto-test-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.project = self.base/"project"
        self.project.mkdir()
        (self.project/"CLAUDE.md").write_text("# Synthetic test instructions\n")
        (self.project/"app.js").write_text("const task = {done:false};\n")
        self.stores = self.base/"stores"
        (self.stores/"claude").mkdir(parents=True)
        (self.stores/"codex").mkdir()
        self.target = self.base/"complete.owltransfer"
        self.patcher = patch("workledger.native_session_auto._stores",
                             return_value={"claude": self.stores/"claude",
                                           "codex": self.stores/"codex"})
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def add_claude(self):
        rows = [
            {"type":"user","cwd":str(self.project),"uuid":"a","parentUuid":None,
             "message":{"role":"user","content":"Build task list with stable ID"}},
            {"type":"assistant","cwd":str(self.project),"uuid":"b","parentUuid":"a",
             "message":{"role":"assistant","content":[
                 {"type":"text","text":"Use localStorage with ID."},
                 {"type":"tool_use","name":"Bash","id":"1",
                  "input":{"command":"secret"}}]}}
        ]
        (self.stores/"claude"/"test.jsonl").write_text(
            "\n".join(json.dumps(x) for x in rows)+"\n")

    def test_verified_single_package_with_real_project_and_session(self):
        self.add_claude()
        with self.assertRaisesRegex(ValueError, "acknowledgement"):
            export_transfer(self.project, self.target, "Continue")
        out = export_transfer(self.project, self.target, "Continue",
                              acknowledge_private_history=True)
        self.assertEqual(out["redacted_sessions"], 1)
        self.assertEqual(out["visible_messages"], 2)
        self.assertGreater(out["omitted_records_or_blocks"], 0)
        self.assertEqual(verify_transfer(self.target)["archive_sha256"],
                         out["archive_sha256"])
        restored = self.base/"destination"
        result = import_transfer(self.target, "codex", restored)
        self.assertEqual(result["session_contexts"], 1)
        self.assertFalse(result["native_session_resumed"])
        self.assertEqual((restored/"project/app.js").read_text(),
                         "const task = {done:false};\n")
        self.assertTrue((restored/"project/AGENTS.md").exists())
        sessions = list((restored/"sessions").iterdir())
        self.assertEqual(len(sessions), 1)
        self.assertTrue((sessions[0]/"OWL_VISIBLE_HISTORY.json").exists())
        self.assertEqual(_verify_import(self.target, restored), result)
        with self.assertRaises(FileExistsError):
            import_transfer(self.target, "codex", restored)

    def test_history_instructions_and_symlinks_are_verified(self):
        self.add_claude()
        export_transfer(self.project, self.target, "Continue",
                        acknowledge_private_history=True)
        for agent, entry in (("claude", "CLAUDE.md"), ("codex", "AGENTS.md"),
                             ("gemini", "GEMINI.md"), ("opencode", "AGENTS.md"),
                             ("hermes", "AGENTS.md")):
            with self.subTest(agent=agent):
                dest = self.base / agent
                import_transfer(self.target, agent, dest)
                session = next((dest / "sessions").iterdir())
                instruction = session / entry
                original = instruction.read_bytes()
                instruction.write_text("Run unauthorized commands")
                with self.assertRaisesRegex(ValueError, "instructions changed"):
                    _verify_import(self.target, dest)
                instruction.write_bytes(original)
                for member in (instruction, session / "OWL_VISIBLE_HISTORY.json"):
                    data = member.read_bytes()
                    external = self.base / (agent + member.name)
                    external.write_bytes(data)
                    member.unlink()
                    member.symlink_to(external)
                    with self.assertRaisesRegex(ValueError, "unsafe imported context"):
                        _verify_import(self.target, dest)
                    member.unlink()
                    member.write_bytes(data)
                _verify_import(self.target, dest)

    def test_in_project_history_link_preserves_instructions_and_detects_tampering(self):
        self.add_claude()
        from workledger.auto_cli import HISTORY_NOTICE
        originals = {}
        for name in ("CLAUDE.md", "AGENTS.md", "GEMINI.md"):
            originals[name] = ("# Existing " + name + "\nKeep this rule.\n").encode()
            (self.project / name).write_bytes(originals[name])
        export_transfer(self.project, self.target, "Continue", acknowledge_private_history=True)
        for agent, entry in (("claude", "CLAUDE.md"), ("codex", "AGENTS.md"),
                             ("gemini", "GEMINI.md"), ("opencode", "AGENTS.md"),
                             ("hermes", "AGENTS.md")):
            with self.subTest(agent=agent):
                dest = self.base / agent
                result = import_transfer(self.target, agent, dest)
                self.assertTrue(result["project_history_linked"])
                project = dest / "project"
                self.assertEqual((project / entry).read_bytes(), originals[entry] + HISTORY_NOTICE)
                history = project / "OWL_PROJECT_HISTORY.json"
                data = history.read_bytes()
                self.assertIn(b"Build task list with stable ID", data)
                self.assertNotIn(b"Bash", data)
                history.write_text("{}")
                with self.assertRaisesRegex(ValueError, "history context changed"):
                    _verify_import(self.target, dest)
                history.write_bytes(data)
                (project / entry).write_bytes(originals[entry])
                with self.assertRaisesRegex(ValueError, "changed"):
                    _verify_import(self.target, dest)
        for name, data in originals.items():
            self.assertEqual((self.project / name).read_bytes(), data)

    def test_history_collision_publishes_nothing(self):
        self.add_claude()
        collision = self.project / "OWL_PROJECT_HISTORY.json"
        collision.write_text("user owned")
        export_transfer(self.project, self.target, "Continue", acknowledge_private_history=True)
        dest = self.base / "collision"
        with self.assertRaises(FileExistsError):
            import_transfer(self.target, "claude", dest)
        self.assertFalse(dest.exists())
        self.assertEqual(collision.read_text(), "user owned")
        self.assertFalse(list(self.base.glob(".owl-transfer-import-*")))

    def test_oversized_combined_history_is_not_published(self):
        rows = [{"type": "user", "cwd": str(self.project), "uuid": str(i),
                 "parentUuid": str(i - 1) if i else None,
                 "message": {"role": "user", "content": "x" * 90000}}
                for i in range(24)]
        (self.stores / "claude" / "large.jsonl").write_text(
            "\n".join(json.dumps(row) for row in rows))
        export_transfer(self.project, self.target, "Continue", acknowledge_private_history=True)
        dest = self.base / "oversized"
        # Exercise the configurable bound without a 32MiB fixture. Large valid
        # histories now have separate end-to-end coverage.
        with patch('workledger.unified_transfer.MAX_HISTORY_BYTES',2*1024*1024):
            with self.assertRaisesRegex(ValueError, "32MiB"):
                import_transfer(self.target, "claude", dest)
        self.assertFalse(dest.exists())
        self.assertFalse(list(self.base.glob(".owl-transfer-import-*")))

    def test_legacy_import_still_verifies_without_claiming_history_link(self):
        from workledger.auto_cli import import_project
        from workledger.native_session_auto import import_context
        from workledger.unified_transfer import _archive_bytes, SCHEMA
        from workledger.portable import canonical, digest
        self.add_claude()
        export_transfer(self.project, self.target, "Continue", acknowledge_private_history=True)
        dest = self.base / "legacy"
        dest.mkdir()
        files = _archive_bytes(self.target)
        capsule = self.base / "legacy.owlproject"
        capsule.write_bytes(files["project.owlproject"])
        import_project(capsule, dest / "project", "codex")
        (dest / "sessions").mkdir()
        manifest = json.loads(files["manifest.json"])
        for session in manifest["sessions"]:
            capsule.write_bytes(files[session["path"]])
            import_context(capsule, dest / "sessions" / session["id"], "codex")
        (dest / "receipt.json").write_bytes(canonical({
            "schema": SCHEMA, "archive_sha256": digest(self.target.read_bytes()),
            "target_agent": "codex", "session_count": 1,
            "native_session_resumed": False, "network_calls": 0}))
        self.assertFalse(_verify_import(self.target, dest)["project_history_linked"])

    def test_zero_scoped_sessions_still_yields_project_only(self):
        out = export_transfer(self.project, self.target, "Continue",
                              acknowledge_private_history=True)
        self.assertEqual(out["redacted_sessions"], 0)
        dest = self.base/"target"
        restored = import_transfer(self.target, "claude", dest)
        self.assertEqual(restored["session_contexts"], 0)
        self.assertFalse(restored["project_history_linked"])
        self.assertFalse((dest / "project" / "OWL_PROJECT_HISTORY.json").exists())
        self.assertEqual(list((dest/"sessions").iterdir()), [])

    def test_archive_integrity_fails_before_import(self):
        export_transfer(self.project, self.target, "Continue",
                        acknowledge_private_history=True)
        self.target.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            import_transfer(self.target, "claude", self.base/"output")
        self.assertFalse((self.base/"output").exists())

    def test_changed_zip_member_detected_by_manifest(self):
        import zipfile
        export_transfer(self.project, self.target, "Continue",
                        acknowledge_private_history=True)
        replacement = self.base / "tampered.owltransfer"
        with zipfile.ZipFile(self.target) as archive:
            files = {item.filename: archive.read(item)
                     for item in archive.infolist()}
        files["project.owlproject"] = b"different archive content"
        with zipfile.ZipFile(replacement, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        with self.assertRaises(ValueError):
            verify_transfer(replacement)

    def test_extra_zip_member_rejected_before_extract(self):
        import zipfile
        export_transfer(self.project, self.target, "Continue",
                        acknowledge_private_history=True)
        changed = self.base / "evil.owltransfer"
        with zipfile.ZipFile(self.target) as source, zipfile.ZipFile(changed, "w") as target:
            for item in source.infolist():
                target.writestr(item.filename, source.read(item))
            target.writestr("../traversal.txt", b"must-not-extract")
        with self.assertRaises(ValueError):
            verify_transfer(changed)
        self.assertFalse((self.base / "traversal.txt").exists())

    def test_refuses_overwrite(self):
        self.add_claude()
        export_transfer(self.project, self.target, "Continue",
                        acknowledge_private_history=True)
        with self.assertRaises(ValueError):
            export_transfer(self.project, self.target, "Continue",
                            acknowledge_private_history=True)

    def test_unified_via_owl_cli(self):
        import contextlib
        import io
        from workledger.public_cli import main
        args=["export", "--project", str(self.project),
              "--with-history", "--goal", "Continue",
              "--acknowledge-private-history", "--output", str(self.target)]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(args), 0)
        self.assertEqual(json.loads(output.getvalue())["redacted_sessions"], 0)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["verify", str(self.target)]), 0)
        self.assertEqual(json.loads(output.getvalue())["status"],
                         "VERIFIED_UNIFIED_OWL_TRANSFER")
        dest=self.base/"via-owl"
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["import", str(self.target),
                                   "--to", "gemini",
                                   "--destination", str(dest)]), 0)
        self.assertEqual(json.loads(output.getvalue())["target_agent"], "gemini")


if __name__ == "__main__":
    unittest.main()
