"""Capability inventory never mistakes static config for a restored runtime."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.capability_inventory import describe, summarize, verify_inventory, INVENTORY_FILE
from workledger.unified_transfer import export_transfer
from workledger.native_continuation import prepare, verify_workspace


class CapabilityInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="owl-capability-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source-project"
        self.source.mkdir()
        (self.source / "README.md").write_text("# Realistic test project\n")
        (self.source / "TASKS.md").write_text("- [ ] Build feature\n")
        (self.source / "AGENTS.md").write_text("# Development instructions\n")
        (self.source / ".claude" / "skills" / "sample-skill").mkdir(parents=True)
        (self.source / ".claude" / "skills" / "sample-skill" / "SKILL.md").write_text(
            "# Test Skill\nOnly documentation; do not activate tools.\n"
        )
        (self.source / ".claude" / "settings.json").write_text(
            '{"hooks":{"PreToolUse":[{"hooks":[{"type":"command","command":"echo NEVER_EXECUTE"}]}]}}'
        )
        (self.source / ".github" / "workflows").mkdir(parents=True)
        (self.source / ".github" / "workflows" / "deploy.yml").write_text(
            "name: fixture\non: workflow_dispatch\njobs: {}\n"
        )
        (self.source / ".codex").mkdir()
        (self.source / ".codex" / "config.toml").write_text("secret configuration excluded\n")
        self.stores = self.root / "stores"
        (self.stores / "claude").mkdir(parents=True)
        (self.stores / "codex").mkdir()
        patcher = patch("workledger.native_session_auto._stores",
                        return_value={"claude": self.stores / "claude",
                                      "codex": self.stores / "codex"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.archive = self.root / "source.owltransfer"
        self.dest = self.root / "ready"

    def test_static_skill_workflow_task_config_coverage_no_activations(self):
        report = describe(self.source)
        self.assertEqual(report["counts"]["skill_or_agent_definitions"], 1)
        self.assertEqual(report["counts"]["workflow_definitions"], 1)
        self.assertEqual(report["counts"]["task_documents"], 1)
        self.assertEqual(report["counts"]["tool_or_agent_config"], 1)
        self.assertEqual(report["counts"]["agent_instructions"], 1)
        self.assertGreaterEqual(report["excluded"]["unsupported_or_ignored"], 1)
        self.assertFalse(any(".codex" in row["path"] for row in report["files"]))
        self.assertFalse(report["credentials_migrated"])
        self.assertEqual(report["running_automations_restored"], 0)
        self.assertEqual(report["native_skills_installed"], 0)
        self.assertEqual(report["network_calls"], 0)
        self.assertEqual(summarize(report)["status"], "STATIC_CAPABILITY_INVENTORY_ONLY")
        self.assertEqual(verify_inventory(self.source, report)["total_files"],
                         report["total_files"])

    def test_real_verified_transfer_carries_inert_inventory(self):
        export_transfer(self.source, self.archive, "Continue",
                        acknowledge_private_history=True)
        result = prepare(self.archive, "codex", self.dest, "Review task files",
                         acknowledge_private_history=True)
        self.assertEqual(result["static_capability_counts"]["workflow_definitions"], 1)
        self.assertEqual(result["static_capability_counts"]["skill_or_agent_definitions"], 1)
        self.assertEqual(result["native_skills_installed"], 0)
        self.assertEqual(result["running_automations_restored"], 0)
        report_path = self.dest / "workspace" / INVENTORY_FILE
        self.assertTrue(report_path.is_file())
        report = json.loads(report_path.read_text())
        self.assertEqual(report["status"], "STATIC_CAPABILITY_INVENTORY_ONLY")
        self.assertEqual(verify_workspace(self.archive, self.dest)["files_changed"], 0)
        self.assertTrue((self.dest / "workspace" / ".github/workflows/deploy.yml").is_file())
        self.assertTrue((self.dest / "workspace" / ".claude/skills/sample-skill/SKILL.md").is_file())
        self.assertFalse((self.source / INVENTORY_FILE).exists())

    def test_tampered_source_report_rejected(self):
        export_transfer(self.source, self.archive, "Continue",
                        acknowledge_private_history=True)
        prepare(self.archive, "claude", self.dest, "Read task files",
                acknowledge_private_history=True)
        file = self.dest / "workspace" / INVENTORY_FILE
        data = json.loads(file.read_text())
        data["native_skills_installed"] = 1
        file.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "capability inventory"):
            verify_workspace(self.archive, self.dest)

    def test_new_project_inspection_preserves_old_owl_inspect_command(self):
        import contextlib
        import io
        from workledger.public_cli import main
        output = io.StringIO()
        with patch("workledger.public_cli.inspect",
                   return_value={"status": "LEGACY_INSPECT_STILL_WORKS"}) as legacy:
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["inspect", str(self.source)]), 0)
            legacy.assert_called_once_with(str(self.source))
        self.assertIn("LEGACY_INSPECT_STILL_WORKS", output.getvalue())
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["inspect", "--project", str(self.source)]), 0)
        self.assertEqual(json.loads(output.getvalue())["status"],
                         "STATIC_CAPABILITY_INVENTORY_ONLY")

    def test_symlinked_inventory_input_rejected(self):
        folder = self.root / "linked"
        folder.symlink_to(self.source, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "ordinary project"):
            describe(folder)


if __name__ == "__main__":
    unittest.main()
