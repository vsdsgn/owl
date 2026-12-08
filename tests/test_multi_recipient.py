"""Paperclip-free independent three-target fan-out acceptance checks."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.multi_recipient import capabilities, plan, apply
from workledger.unified_transfer import export_transfer, _verify_import

HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None
PASS = "Only synthetic test passphrase for OWL 2026"


class MultiRecipientTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="owl-fanout-test-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.project = self.base / "project"
        self.project.mkdir()
        (self.project / "CLAUDE.md").write_text("# Synthetic task project\n")
        (self.project / "TASKS.md").write_text("- [ ] Implement a counter\n- [x] Review scope\n")
        self.stores = self.base / "agent-store"
        (self.stores / "claude").mkdir(parents=True)
        (self.stores / "codex").mkdir()
        self.patch = patch("workledger.native_session_auto._stores",
                           return_value={"claude": self.stores / "claude",
                                         "codex": self.stores / "codex"})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.unsealed = self.base / "source.owltransfer"
        self.sealed = self.base / "source.owlsealed"
        self.dest = self.base / "recipients"

    def _make_session(self):
        lines = [
            {"type":"user", "cwd":str(self.project), "uuid":"1", "parentUuid":None,
             "message":{"role":"user","content":"Keep the project's tasks."}},
            {"type":"assistant","cwd":str(self.project),"uuid":"2","parentUuid":"1",
             "message":{"role":"assistant","content":[
                 {"type":"text","text":"Make the task runner offline."},
                 {"type":"tool_use","name":"Bash","id":"tool-1","input":{"command":"exit 0"}}
             ]}}
        ]
        (self.stores / "claude" / "synthetic.jsonl").write_text(
            "\n".join(json.dumps(row) for row in lines) + "\n"
        )

    def test_capability_matrix_distinguishes_cloud_from_local(self):
        result = capabilities()
        self.assertFalse(result["paperclip_required"])
        self.assertTrue(result["local_agent_workspaces"]["claude"]["project_files"])
        self.assertFalse(
            result["consumer_cloud_accounts"]["chatgpt-web"]["automatic_account_import_implemented"]
        )

    def test_one_plain_archive_to_three_distinct_workspaces(self):
        self._make_session()
        export_transfer(self.project, self.unsealed, "Continue project tasks",
                        acknowledge_private_history=True)
        preview = plan(self.unsealed, ["gemini", "claude", "codex"], self.dest)
        self.assertEqual(preview["status"], "LOCAL_FANOUT_PLAN_VERIFIED")
        self.assertEqual(preview["redacted_sessions"], 1)
        self.assertFalse(preview["cloud_account_import_performed"])
        with self.assertRaisesRegex(ValueError, "destination approval"):
            apply(self.unsealed, ["gemini", "claude", "codex"], self.dest)
        with self.assertRaisesRegex(ValueError, "plaintext"):
            apply(self.unsealed, ["gemini", "claude", "codex"], self.dest,
                  approve_destinations=True)
        with self.assertRaisesRegex(ValueError, "private session"):
            apply(self.unsealed, ["gemini", "claude", "codex"], self.dest,
                  approve_destinations=True, allow_plaintext=True)
        self.assertFalse(self.dest.exists())
        out = apply(self.unsealed, ["gemini", "claude", "codex"], self.dest,
                    approve_destinations=True, allow_plaintext=True,
                    acknowledge_multi_recipient_disclosure=True)
        self.assertEqual(out["status"], "VERIFIED_PAPERCLIP_FREE_LOCAL_FANOUT")
        self.assertEqual(out["recipients"], ["claude", "codex", "gemini"])
        for name, instruction in [
            ("claude", "CLAUDE.md"), ("codex", "AGENTS.md"),
            ("gemini", "GEMINI.md")
        ]:
            self.assertTrue((self.dest / name / "project" / instruction).is_file())
            self.assertTrue((self.dest / name / "project" / "TASKS.md").is_file())
            self.assertEqual(
                _verify_import(self.unsealed, self.dest / name)["target_agent"],
                name
            )
        self.assertTrue((self.dest / "READY.json").is_file())
        self.assertEqual(out["network_calls"], 0)
        with self.assertRaises(FileExistsError):
            apply(self.unsealed, ["claude", "codex", "gemini"], self.dest,
                  approve_destinations=True, allow_plaintext=True,
                  acknowledge_multi_recipient_disclosure=True)

    @unittest.skipUnless(HAS_CRYPTO, "Optional cryptography needed")
    def test_sealed_one_password_three_recipients(self):
        from workledger.secure_backup import backup
        self._make_session()
        backup(self.project, self.sealed, "Continue safely", PASS,
               acknowledge_private_history=True)
        preview = plan(self.sealed, ["claude", "codex", "gemini"], self.dest)
        self.assertTrue(preview["requires_passphrase"])
        self.assertFalse(preview["authenticated_transfer_checked"])
        self.assertIsNone(preview["redacted_sessions"])
        with self.assertRaisesRegex(ValueError, "tampered|wrong"):
            apply(self.sealed, ["claude", "codex", "gemini"], self.dest,
                  approve_destinations=True,
                  acknowledge_multi_recipient_disclosure=True,
                  passphrase="a wrong but long test password")
        self.assertFalse(self.dest.exists())
        out = apply(self.sealed, ["claude", "codex", "gemini"], self.dest,
                    approve_destinations=True,
                    acknowledge_multi_recipient_disclosure=True,
                    passphrase=PASS)
        self.assertEqual(out["visible_sessions_per_recipient"], 1)
        self.assertFalse(out["paperclip_required"])
        self.assertFalse(list(self.base.glob(".owl-fanout-private-*")))
        self.assertFalse(list(self.base.glob("*.owltransfer")))

    def test_cloud_account_is_not_spoofed_as_working_local_target(self):
        export_transfer(self.project, self.unsealed, "Continue",
                        acknowledge_private_history=True)
        with self.assertRaisesRegex(ValueError, "unsupported local recipient"):
            plan(self.unsealed, ["chatgpt-web"], self.dest)
        self.assertFalse(self.dest.exists())

    def test_partial_failure_leaves_no_published_workspaces(self):
        export_transfer(self.project, self.unsealed, "Continue",
                        acknowledge_private_history=True)
        from workledger.unified_transfer import import_transfer as real_import
        counter = {"n":0}
        def broken(*args, **kwargs):
            counter["n"] += 1
            if counter["n"] == 2:
                raise RuntimeError("synthetic recipient failure")
            return real_import(*args, **kwargs)
        with patch("workledger.multi_recipient.import_transfer", side_effect=broken):
            with self.assertRaisesRegex(RuntimeError, "recipient failure"):
                apply(self.unsealed, ["claude", "codex", "gemini"], self.dest,
                      approve_destinations=True, allow_plaintext=True)
        self.assertFalse(self.dest.exists())

    def test_duplicate_recipients_rejected(self):
        export_transfer(self.project, self.unsealed, "Continue",
                        acknowledge_private_history=True)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            plan(self.unsealed, ["claude", "claude"], self.dest)

    def test_cli_does_not_require_paperclip(self):
        from workledger.public_cli import main
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(main(["distribute", "capabilities"]), 0)
        self.assertEqual(
            json.loads(stdout.getvalue())["paperclip_required"], False
        )


if __name__ == "__main__":
    unittest.main()
