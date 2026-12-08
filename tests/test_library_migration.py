"""Two-project, three-local-agent library migration without Paperclip."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.library_migration import inventory, migrate, verify_library

HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None
PASSWORD = "An entirely synthetic strong backup password 2026"


@unittest.skipUnless(HAS_CRYPTO, "Encrypted library migration requires secure extra")
class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-library-test-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.library = self.base / "workspace"
        self.library.mkdir()
        self.one = self.library / "Pocket-Tasks"
        self.one.mkdir()
        (self.one / "CLAUDE.md").write_text("# Pocket Tasks synthetic\n")
        (self.one / "TASKS.md").write_text("- [ ] Add stable IDs\n")
        self.two = self.library / "Finance Helper"
        self.two.mkdir()
        (self.two / "README.md").write_text("# Finance Helper synthetic\n")
        (self.two / "app.py").write_text("print('offline synthetic test')\n")
        (self.library / ".git").mkdir()
        (self.library / "unrelated").mkdir()
        (self.library / "unsafe").symlink_to(self.one, target_is_directory=True)
        self.stores = self.base / "stores"
        (self.stores / "claude").mkdir(parents=True)
        (self.stores / "codex").mkdir()
        self.patch = patch("workledger.native_session_auto._stores",
                           return_value={"claude":self.stores/"claude",
                                         "codex":self.stores/"codex"})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.out = self.base / "migrated"

    def test_inventory_only_includes_verified_project_directories(self):
        found = inventory(self.library)
        self.assertEqual(found["project_count"], 2)
        self.assertEqual([x["name"] for x in found["projects"]],
                         ["Finance Helper", "Pocket-Tasks"])
        self.assertEqual(sum(x["task_documents_detected"] for x in found["projects"]), 1)
        self.assertEqual(found["cloud_account_changes"], 0)

    def test_two_projects_replicated_across_three_agents(self):
        result = migrate(
            self.library, self.out, ["gemini", "codex", "claude"],
            "Continue synthetic projects", PASSWORD,
            approve_destinations=True, acknowledge_private_history=True,
            acknowledge_multi_recipient_disclosure=True,
        )
        self.assertEqual(result["project_count"], 2)
        self.assertEqual(result["recipient_workspaces"], 6)
        self.assertEqual(result["task_documents_copied"], 1)
        self.assertEqual(result["native_task_objects_created"], 0)
        self.assertFalse(result["paperclip_required"])
        for project in ("Finance Helper", "Pocket-Tasks"):
            for target in ("claude", "codex", "gemini"):
                self.assertTrue(
                    (self.out/"recipients"/project/target/"project").is_dir()
                )
        self.assertTrue((self.out/"recipients"/"Pocket-Tasks"/"codex"/
                         "project"/"TASKS.md").is_file())
        check = verify_library(self.out, PASSWORD)
        self.assertEqual(check["status"], "VERIFIED_PAPERCLIP_FREE_PROJECT_LIBRARY")
        self.assertEqual(check["recipient_workspaces"], 6)
        self.assertFalse(list(self.base.glob(".owl-library-verify-*")))
        self.assertFalse(list(self.base.glob(".owl-fanout-private-*")))

    def test_bulk_history_is_scoped_linked_and_reverified(self):
        row = {"type": "user", "cwd": str(self.one), "uuid": "a", "parentUuid": None,
               "message": {"role": "user", "content": "Remember ticket prefix OWL-HISTORY-ONLY"}}
        (self.stores / "claude" / "history.jsonl").write_text(json.dumps(row) + "\n")
        migrate(self.library, self.out, ["claude", "codex", "gemini"], "Continue", PASSWORD,
                approve_destinations=True, acknowledge_private_history=True,
                acknowledge_multi_recipient_disclosure=True)
        for agent, entry in (("claude", "CLAUDE.md"), ("codex", "AGENTS.md"),
                             ("gemini", "GEMINI.md")):
            project = self.out / "recipients" / "Pocket-Tasks" / agent / "project"
            self.assertIn("OWL_PROJECT_HISTORY.json", (project / entry).read_text())
            self.assertIn("OWL-HISTORY-ONLY", (project / "OWL_PROJECT_HISTORY.json").read_text())
            other = self.out / "recipients" / "Finance Helper" / agent / "project"
            self.assertFalse((other / "OWL_PROJECT_HISTORY.json").exists())
        self.assertEqual(verify_library(self.out, PASSWORD)["recipient_workspaces"], 6)
        (project / "OWL_PROJECT_HISTORY.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "history context changed"):
            verify_library(self.out, PASSWORD)

    def test_consent_missing_blocks_migration_without_output(self):
        with self.assertRaisesRegex(ValueError, "approvals"):
            migrate(self.library, self.out, ["claude", "gemini"],
                    "Continue", PASSWORD, approve_destinations=True,
                    acknowledge_private_history=True)
        self.assertFalse(self.out.exists())

    def test_wrong_password_and_tamper_fails_verification(self):
        migrate(self.library, self.out, ["codex"], "Continue", PASSWORD,
                approve_destinations=True, acknowledge_private_history=True,
                acknowledge_multi_recipient_disclosure=True)
        with self.assertRaisesRegex(ValueError, "wrong passphrase"):
            verify_library(self.out, "Wrong password and long enough for tests")
        (self.out/"recipients"/"Pocket-Tasks"/"codex"/"project"/"TASKS.md").write_text(
            "Unexpected edited task\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            verify_library(self.out, PASSWORD)

    def test_synthetic_failure_rolls_back_whole_library(self):
        from workledger.library_migration import fanout as real_fanout
        counter={"n":0}
        def broken(*args,**kwargs):
            counter["n"]+=1
            if counter["n"]==2:
                raise ValueError("synthetic second-project failure")
            return real_fanout(*args,**kwargs)
        with patch("workledger.library_migration.fanout", side_effect=broken):
            with self.assertRaisesRegex(ValueError, "second-project failure"):
                migrate(self.library, self.out, ["codex","gemini"],
                        "Continue", PASSWORD, approve_destinations=True,
                        acknowledge_private_history=True,
                        acknowledge_multi_recipient_disclosure=True)
        self.assertFalse(self.out.exists())

    def test_cli_inventory_has_no_private_history(self):
        from workledger.public_cli import main
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["library","scan","--root",str(self.library)]),0)
        data=json.loads(output.getvalue())
        self.assertEqual(data["project_count"], 2)
        self.assertEqual(data["network_calls"], 0)


if __name__=="__main__":
    unittest.main()
