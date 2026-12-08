"""Opt-in global definitions: exact scoped sources, no secret-bearing config values."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.user_capabilities import collect, preview, snapshot, verify
from workledger.native_continuation import from_project


class GlobalDefinitionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-global-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.output = self.root / "snapshot"
        good = self.home / ".claude/skills/my-designer-skill"
        good.mkdir(parents=True)
        (good / "SKILL.md").write_text("# Design Review\nReview exported UX files.\n")
        (good / "run.sh").write_text("echo MUST_NOT_BE_COPIED\n")
        risky = self.home / ".claude/skills/bad-token"
        risky.mkdir()
        (risky / "SKILL.md").write_text("# bad\napi_key: \"some-very-secret-value\"\n")
        codex = self.home / ".codex/skills/codex-skill"
        codex.mkdir(parents=True)
        (codex / "SKILL.md").write_text("# Local Codex skill\nRead-only notes.\n")
        settings = self.home / ".claude/settings.json"
        settings.write_text(json.dumps({"mcpServers": {
            "figma": {"command": "npx", "args":["--token", "TOKEN-SECRET-VALUE"],
                       "env":{"API_KEY":"TOKEN-SECRET-VALUE"}},
            "private-endpoint": {"url":"https://hidden.example/TOKEN-SECRET-VALUE"}
        }, "apiKey": "TOKEN-SECRET-VALUE"}))
        (self.home / ".codex/config.toml").write_text(
            '[mcp_servers.git]\ncommand = "TOKEN-SECRET-VALUE"\n')
        project = self.root / "project"
        project.mkdir()
        (project / "README.md").write_text("# Safe fixture project\n")
        self.project = project
        self.dest = self.root / "direct"
        self.native_store = self.root / "native"
        (self.native_store / "claude").mkdir(parents=True)
        (self.native_store / "codex").mkdir()
        patcher = patch("workledger.native_session_auto._stores",
                        return_value={"claude": self.native_store / "claude",
                                      "codex": self.native_store / "codex"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_preview_and_snapshot_never_copy_global_settings_values(self):
        result = preview(self.home, ["claude", "codex"])
        self.assertEqual(result["skill_definitions"], 2)
        self.assertEqual(result["mcp_server_names_only"], 3)
        self.assertEqual(result["excluded"]["credentials_risk_rejected"],1)
        self.assertFalse(result["skill_contents_guaranteed_secret_free"])
        self.assertFalse(result["global_config_credentials_exported"])
        with self.assertRaisesRegex(ValueError, "explicit permission"):
            snapshot(self.home,["claude","codex"],self.output)
        self.assertFalse(self.output.exists())
        created = snapshot(self.home,["claude","codex"],self.output,
                           acknowledge_private_config=True)
        self.assertEqual(created["skill_definitions"],2)
        self.assertFalse(created["global_config_credentials_transferred"])
        checked = verify(self.output)
        self.assertEqual(checked["mcp_server_names_only"],3)
        all_text = "\n".join(p.read_text() for p in self.output.rglob("*")
                             if p.is_file())
        self.assertNotIn("TOKEN-SECRET-VALUE",all_text)
        self.assertNotIn("MUST_NOT_BE_COPIED",all_text)
        self.assertNotIn("some-very-secret-value",all_text)
        self.assertTrue((self.home / ".claude/settings.json").exists())
        self.assertFalse((self.output / "skills/claude/000-my-designer-skill/run.sh").exists())
        self.assertEqual(len(list(self.output.rglob("SKILL.md"))),2)

    def test_source_symlinks_skipped_including_parent(self):
        target = self.home / "secrets"
        target.mkdir()
        (target / "SKILL.md").write_text("# should not be scanned\n")
        (self.home / ".gemini").symlink_to(target,target_is_directory=True)
        (self.home / ".codex/skills/symlink").symlink_to(target,target_is_directory=True)
        result, documents = collect(self.home,["codex","gemini"])
        self.assertEqual(len(documents),1)
        self.assertEqual(len(result["skills"]),1)

    def test_changed_skill_bytes_and_extra_files_rejected(self):
        snapshot(self.home,["claude"],self.output,
                 acknowledge_private_config=True)
        skill = next(self.output.rglob("SKILL.md"))
        skill.write_text("# modified")
        with self.assertRaisesRegex(ValueError, "changed"):
            verify(self.output)
        skill.write_text("# Design Review\nReview exported UX files.\n")
        self.assertEqual(verify(self.output)["skill_definitions"],1)
        (self.output / "secrets.txt").write_text("bad")
        with self.assertRaisesRegex(ValueError, "extra or missing"):
            verify(self.output)

    def test_tampered_manifest_can_not_include_mcp_commands(self):
        snapshot(self.home,["claude"],self.output,
                 acknowledge_private_config=True)
        report = self.output / "GLOBAL_CAPABILITIES.json"
        ready = self.output / "READY.json"
        manifest = json.loads(report.read_text())
        manifest["mcp"]["claude"]["mcp"][0]["command"] = "secret"
        from workledger.portable import digest,canonical
        report.write_bytes(canonical(manifest))
        records = json.loads(ready.read_text())
        records["files"]["GLOBAL_CAPABILITIES.json"] = digest(report.read_bytes())
        ready.write_bytes(canonical(records))
        with self.assertRaisesRegex(ValueError, "unsafe MCP"):
            verify(self.output)

    def test_direct_local_project_global_snapshot_requires_both_consents(self):
        with self.assertRaisesRegex(ValueError, "global definitions"):
            from_project(self.project,"codex",self.dest,"Read project",
                         acknowledge_private_history=True,
                         include_global_definitions=True)
        self.assertFalse(self.dest.exists())
        result = from_project(self.project,"codex",self.dest,"Read project",
                              acknowledge_private_history=True,
                              include_global_definitions=True,
                              acknowledge_global_config=True,
                              global_home=self.home)
        self.assertFalse(result["global_skill_definitions_activated"])
        self.assertEqual(result["global_mcp_connections_reauthorized"],0)
        self.assertEqual(result["user_global_definitions"]["skill_definitions"],2)
        self.assertTrue((self.dest / "global-definitions/READY.json").exists())
        self.assertFalse((self.dest / "continuation/workspace/skills").exists())
        self.assertEqual(verify(self.dest / "global-definitions")["mcp_connected"],0)
        self.assertTrue((self.project / "README.md").exists())
        self.assertFalse((self.project / "GLOBAL_CAPABILITIES.json").exists())
        self.assertFalse(result["model_called"])


if __name__ == "__main__":
    unittest.main()
