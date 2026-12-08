"""Installable OWL terminal onboarding with genuine local-only guarantees."""
import io
import importlib.util
import json
import os
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from workledger.connect_manager import (
    read_registry, add_export, disconnect, status, available_sources,
)
from workledger.quickstart import (
    run_cloud_migration, run_local_migration, run_unified_migration,
    unified_routes, wizard, _choose,
)

SECRET = "a synthetic 2026 passphrase for OWL local testing"
HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None


class QuickstartTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-setup-test-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.config = self.base / "config"
        self.exports = self.base / "exports"
        self.exports.mkdir()
        self.chatgpt = self.exports / "chatgpt.zip"
        self.claude = self.exports / "claude.zip"
        with zipfile.ZipFile(self.chatgpt, "w") as z:
            z.writestr("conversations.json", json.dumps([{
                "conversation_id": "gpt-sample", "title": "Synthetic Tasks",
                "current_node": "user",
                "mapping": {
                    "user": {"parent": None, "message": {
                        "author": {"role": "user"}, "content": {
                            "parts": ["Write a synthetic Todo app\n- [ ] Save tasks"]}}}
                }
            }]))
        with zipfile.ZipFile(self.claude, "w") as z:
            z.writestr("conversations.json", json.dumps([{
                "uuid": "claude-sample", "name": "Synthetic Progress",
                "chat_messages": [
                    {"sender": "human", "text": "What should we test?"},
                    {"sender": "assistant", "text": "Use a unit test."},
                ],
            }]))
        self.projects = self.base / "projects"
        self.projects.mkdir()
        one = self.projects / "Counter"
        one.mkdir()
        (one / "README.md").write_text("# Counter fixture\n")
        (one / "TASKS.md").write_text("- [ ] Counter increment\n")
        two = self.projects / "Notes"
        two.mkdir()
        (two / "CLAUDE.md").write_text("# Notes fixture\n")
        (two / "app.py").write_text("print('fixture')\n")

    def register(self):
        add_export("chatgpt-web", self.chatgpt, self.config)
        add_export("claude-web", self.claude, self.config)

    def test_status_does_not_require_config_or_read_credentials(self):
        result = status(self.config)
        self.assertFalse(result["secrets_saved"])
        self.assertFalse(result["account_oauth_connected"])
        self.assertFalse(result["paperclip_required"])
        self.assertEqual(result["network_calls"], 0)
        self.assertEqual(len(result["entries"]), 8)
        self.assertFalse(self.config.exists())

    def test_validate_export_path_then_store_only_reference_privately(self):
        self.register()
        entry = read_registry(self.config)
        self.assertEqual(set(entry["exports"]), {"chatgpt-web", "claude-web"})
        registry = self.config / "connections.json"
        self.assertEqual(stat.S_IMODE(registry.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o700)
        raw = registry.read_text()
        self.assertNotIn("Synthetic Tasks", raw)
        self.assertNotIn("Write a synthetic Todo app", raw)
        self.assertEqual(len(available_sources(self.config)), 2)
        removed = disconnect("claude-web", self.config)
        self.assertTrue(removed["was_registered"])
        self.assertFalse(removed["source_file_deleted"])
        self.assertTrue(self.claude.exists())
        self.assertEqual(len(available_sources(self.config)), 1)

    def test_registered_path_must_be_valid_provider_export(self):
        wrong = self.exports / "wrong.zip"
        with zipfile.ZipFile(wrong, "w") as z:
            z.writestr("unrelated.json", "[]")
        with self.assertRaisesRegex(ValueError, "not found"):
            add_export("chatgpt-web", wrong, self.config)
        self.assertFalse(self.config.exists())

    def test_registry_symlink_protection(self):
        self.config.mkdir()
        (self.config / "connections.json").symlink_to(self.chatgpt)
        with self.assertRaisesRegex(ValueError, "symlink"):
            read_registry(self.config)
        with self.assertRaisesRegex(ValueError, "symlink"):
            add_export("chatgpt-web", self.chatgpt, self.config)

    @unittest.skipUnless(HAS_CRYPTO, "OWL secure extra required")
    def test_cloud_two_sources_to_two_local_recipients(self):
        self.register()
        responses = iter(["", "1,2", "YES"])
        output = io.StringIO()
        result = run_cloud_migration(
            lambda msg: next(responses), lambda msg: SECRET,
            output, base=self.config,
        )
        self.assertEqual(result["status"], "BULK_CLOUD_EXPORT_TO_LOCAL_TARGETS_VERIFIED")
        self.assertEqual(result["sources"], 2)
        self.assertEqual(result["conversations"], 2)
        self.assertEqual(result["targets"], ["claude", "codex"])
        self.assertFalse(result["paperclip_required"])
        root = Path(result["destination"])
        self.assertTrue((root / "all.owlcloudsealed").is_file())
        self.assertTrue((root / "recipients/claude/CLAUDE.md").is_file())
        self.assertTrue((root / "recipients/codex/AGENTS.md").is_file())
        self.assertIn("cloud accounts unchanged", output.getvalue())
        self.assertNotIn("Write a synthetic Todo app", output.getvalue())

    def test_refused_cloud_consent_does_not_publish_data(self):
        self.register()
        response = iter(["", "1", "no"])
        with self.assertRaisesRegex(ValueError, "no explicit confirmation"):
            run_cloud_migration(
                lambda msg: next(response), lambda msg: SECRET,
                io.StringIO(), base=self.config
            )
        self.assertFalse((self.config / "transfers").exists())

    @unittest.skipUnless(HAS_CRYPTO, "OWL secure extra required")
    def test_local_all_projects_into_two_targets(self):
        responses = iter([str(self.projects), "1,2", "YES"])
        result = run_local_migration(
            lambda msg: next(responses), lambda msg: SECRET,
            io.StringIO(), base=self.config,
        )
        self.assertEqual(result["status"], "BULK_LOCAL_PROJECTS_VERIFIED")
        self.assertEqual(result["projects"], 2)
        self.assertEqual(result["recipient_workspaces"], 4)
        root = Path(result["destination"])
        self.assertTrue((root / "recipients/Counter/codex/project/TASKS.md").is_file())

    @unittest.skipUnless(HAS_CRYPTO, "OWL secure extra required")
    def test_single_batch_combines_registered_cloud_and_local_projects(self):
        self.register()
        # 1/2 = registered exports, 3 = selected local library.
        responses = iter(["all", str(self.projects), "1,2", "YES"])
        emitted = io.StringIO()
        result = run_unified_migration(
            lambda prompt: next(responses),
            lambda prompt: SECRET,
            emitted, base=self.config,
        )
        self.assertEqual(result["status"], "VERIFIED_MIXED_SOURCE_LOCAL_HANDOFF")
        self.assertEqual(result["source_categories"], 2)
        self.assertEqual(result["recipient_contexts_verified"], 6)
        self.assertEqual(result["targets"], ["claude", "codex"])
        self.assertEqual(result["outcomes"]["cloud"]["source_exports"], 2)
        self.assertEqual(result["outcomes"]["cloud"]["conversations"], 2)
        self.assertEqual(result["outcomes"]["local_projects"]["projects"], 2)
        self.assertEqual(result["outcomes"]["local_projects"]["local_contexts"], 4)
        root = Path(result["destination"])
        self.assertTrue((root / "cloud/all.owlcloudsealed").exists())
        self.assertTrue((root / "projects/backups/Counter.owlsealed").exists())
        self.assertTrue((root / "cloud/recipients/codex/AGENTS.md").exists())
        self.assertTrue((root / "projects/recipients/Counter/codex/project/TASKS.md").exists())
        self.assertFalse(result["native_cloud_accounts_modified"])
        self.assertEqual(result["native_task_objects_created"], 0)
        self.assertNotIn("Write a synthetic Todo app", emitted.getvalue())
        self.assertIn("Cloud account chats", emitted.getvalue())
        self.assertTrue(self.chatgpt.exists() and self.claude.exists())

    @unittest.skipUnless(HAS_CRYPTO, "OWL secure extra required")
    def test_single_batch_only_local_without_registered_cloud(self):
        # Enter defaults to the only available source: local folder.
        responses = iter(["", str(self.projects), "2", "YES"])
        result = run_unified_migration(
            lambda prompt: next(responses),
            lambda prompt: SECRET,
            io.StringIO(), base=self.config,
        )
        self.assertEqual(result["source_categories"], 1)
        self.assertEqual(result["recipient_contexts_verified"], 2)
        self.assertEqual(result["targets"], ["codex"])
        self.assertEqual(set(result["outcomes"]), {"local_projects"})
        self.assertFalse((Path(result["destination"]) / "cloud").exists())

    @unittest.skipUnless(HAS_CRYPTO, "OWL secure extra required")
    def test_single_batch_defaults_all_registered_exports_only(self):
        self.register()
        # Enter does not force an unrelated local directory.
        responses = iter(["", "1", "YES"])
        result = run_unified_migration(
            lambda prompt: next(responses),
            lambda prompt: SECRET,
            io.StringIO(), base=self.config,
        )
        self.assertEqual(result["source_categories"], 1)
        self.assertEqual(result["recipient_contexts_verified"], 1)
        self.assertEqual(result["outcomes"]["cloud"]["source_exports"], 2)
        self.assertEqual(set(result["outcomes"]), {"cloud"})

    def test_single_batch_cancelled_before_scanning_private_history(self):
        self.register()
        responses = iter(["1", "1", "no"])
        with self.assertRaisesRegex(ValueError, "no explicit confirmation"):
            run_unified_migration(
                lambda prompt: next(responses),
                lambda prompt: SECRET,
                io.StringIO(), base=self.config,
            )
        self.assertFalse((self.config / "transfers").exists())

    @unittest.skipUnless(HAS_CRYPTO, "OWL secure extra required")
    def test_single_batch_failure_after_cloud_rolls_back_all_new_outputs(self):
        self.register()
        responses = iter(["all", str(self.projects), "1", "YES"])
        with patch("workledger.quickstart.migrate_library",
                   side_effect=RuntimeError("synthetic local migration failed")):
            with self.assertRaisesRegex(RuntimeError, "synthetic local migration failed"):
                run_unified_migration(
                    lambda prompt: next(responses),
                    lambda prompt: SECRET,
                    io.StringIO(), base=self.config,
                )
        output_parent = self.config / "transfers"
        self.assertTrue(output_parent.exists())
        self.assertFalse(list(output_parent.iterdir()))
        self.assertTrue(self.chatgpt.exists())
        self.assertTrue((self.projects / "Counter/TASKS.md").is_file())

    def test_all_recipients_can_be_chosen_in_one_input(self):
        from workledger.quickstart import _select_targets, TARGETS
        output = io.StringIO()
        with patch("workledger.auto_cli.detect", return_value={"runtimes": {
                name: {"cli_installed": False} for name in TARGETS}}):
            chosen = _select_targets(lambda prompt: "all", output)
        self.assertEqual(chosen, list(TARGETS))
        self.assertIn("creates local files only", output.getvalue())

    def test_routes_do_not_claim_cloud_native_writes(self):
        result = unified_routes()
        self.assertEqual(result["status"], "OWL_MIGRATION_ROUTE_CAPABILITIES")
        self.assertFalse(result["native_cloud_accounts_modified"])
        self.assertTrue(result["supports_cloud_and_local_sources_in_one_batch"])
        self.assertFalse(result["not_native_destinations"]["claude-web"]
                         ["native_account_import_implemented"])
        from workledger.public_cli import main
        output = io.StringIO()
        with patch("sys.stdout", output):
            self.assertEqual(main(["migrate", "--routes"]), 0)
        self.assertEqual(json.loads(output.getvalue())["status"],
                         "OWL_MIGRATION_ROUTE_CAPABILITIES")

    def test_main_wizard_status_then_exit(self):
        answers = iter(["1", "0"])
        out = io.StringIO()
        result = wizard(lambda msg: next(answers), lambda msg: SECRET,
                        out, base=self.config)
        self.assertEqual(result["status"], "OWL_EXITED")
        self.assertIn("OWL connections", out.getvalue())
        self.assertFalse(self.config.exists())

    def test_choose_rejects_incorrect_or_duplicate_choices(self):
        values = iter(["1,1", "3", "1,2"])
        out = io.StringIO()
        result = _choose(["a", "b"], "Select: ", lambda msg: next(values),
                         out, multiple=True)
        self.assertEqual(result, ["a", "b"])

    def test_native_login_is_delegated_only_after_approval(self):
        from workledger.connect_manager import native_login
        with self.assertRaisesRegex(ValueError, "explicit authorization"):
            native_login("codex")
        with patch("workledger.connect_manager.shutil.which", return_value="/usr/bin/codex"), \
             patch("workledger.connect_manager.subprocess.run") as run:
            run.return_value.returncode = 0
            result = native_login("codex", approve_native_login=True)
        self.assertEqual(result["status"], "NATIVE_LOGIN_COMMAND_COMPLETED")
        self.assertFalse(result["credential_stored_by_owl"])
        run.assert_called_once_with(["/usr/bin/codex", "login"], check=False)

    def test_native_auth_check_displays_no_cli_output(self):
        from workledger.connect_manager import check_native_auth
        with patch("workledger.connect_manager.shutil.which", return_value="/usr/bin/claude"), \
             patch("workledger.connect_manager.subprocess.run") as run:
            run.return_value.returncode = 0
            result = check_native_auth("claude")
        self.assertEqual(result["status"], "native_cli_authenticated")
        self.assertFalse(result["account_token_read_by_owl"])
        self.assertFalse(result["oauth_access_to_web_chats"])
        self.assertEqual(run.call_args.args[0], ["/usr/bin/claude", "auth", "status"])

    def test_public_cli_subcommand_integrations(self):
        from workledger.public_cli import main
        with patch.dict(os.environ, {"OWL_CONFIG_HOME": str(self.config)}):
            output = io.StringIO()
            with patch("sys.stdout", output):
                self.assertEqual(main(["status", "--json"]), 0)
            self.assertEqual(json.loads(output.getvalue())["schema"],
                             "owl-connections-1")
            output = io.StringIO()
            with patch("sys.stdout", output):
                self.assertEqual(main(["connect", "add", "chatgpt-web",
                                       "--export", str(self.chatgpt)]), 0)
            self.assertEqual(json.loads(output.getvalue())["status"],
                             "OFFICIAL_EXPORT_REGISTERED")
            output = io.StringIO()
            with patch("sys.stdout", output):
                self.assertEqual(main(["migrate", "--list"]), 0)
            self.assertIn("chatgpt-web", output.getvalue())


if __name__ == "__main__":
    unittest.main()
