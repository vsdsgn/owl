"""Offline standalone project-capsule tests: synthetic code only."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from workledger.project_capsule import (
    pack_project, verify_capsule, restore_project, verify_restored,
)
from workledger.portable import digest


def fixture(root):
    root.mkdir()
    for folder in ("src", "config", "deploy", "data", "scripts",
                   ".claude/skills/ux-writer"):
        (root / folder).mkdir(parents=True)
    entries = {
        "CLAUDE.md": "# Synthetic Project\nNo external writes.\n",
        ".gitlab-ci.yml": "stages: [test]\n",
        "Dockerfile": "FROM node:22-alpine\n",
        "src/index.js": "console.log('synthetic test')\n",
        "config/automations.json": '{"weekly":{"enabled":false}}\n',
        ".claude/skills/ux-writer/SKILL.md": "---\nname: ux-writer\n---\n",
        ".env.example": "SLACK_BOT_TOKEN=\nWORKER_ENABLED=false\n",
        ".gitignore": ".env\nnode_modules/\n",
        ".dockerignore": "data/\n",
        "data/users.example.json": '{"example": true}\n',
        "src/users.js": "module.exports = {}\n",
        "scripts/oauth-access-test.js": "console.log('test')\n",
        "deploy/rollback.sh": "#!/usr/bin/env sh\nexit 0\n",
    }
    for name, body in entries.items():
        p = root / name
        p.write_text(body)
        if name.endswith(".sh"):
            p.chmod(0o700)
    return sorted(entries)


class CapsuleTests(unittest.TestCase):
    def test_round_trip_all_layers_including_automation_deploy_and_claude(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "source"
            paths = fixture(source)
            bundle = base / "capsule.zip"
            destination = base / "recipient"
            made = pack_project(source, paths, bundle)
            self.assertEqual(made["status"], "VERIFIED_STATIC_PROJECT_CAPSULE")
            self.assertEqual(made["files"], len(paths))
            self.assertEqual(made["skill_files"], 1)
            self.assertEqual(made["automation_config_files"], 1)
            self.assertEqual(made["deployment_config_files"], 2)
            self.assertFalse(made["secrets_transferred"])
            self.assertEqual(verify_capsule(bundle), made)
            restored = restore_project(bundle, destination)
            self.assertEqual(restored["status"], "VERIFIED_PROJECT_RESTORED_OFFLINE")
            self.assertEqual(restored, verify_restored(bundle, destination))
            for name in paths:
                self.assertEqual((source / name).read_bytes(),
                                 (destination / name).read_bytes())
            self.assertEqual(destination.stat().st_mode & 0o077, 0)
            self.assertEqual(bundle.stat().st_mode & 0o077, 0)
            self.assertTrue(os.access(destination/"deploy/rollback.sh", os.X_OK))
            self.assertFalse((destination/".git").exists())
            self.assertEqual(sorted(p.name for p in (destination/"data").iterdir()),
                             ["users.example.json"])
            self.assertFalse((destination/"data"/"users.json").exists())

    def test_essential_claude_entrypoint_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"source"
            items = fixture(root)
            with self.assertRaisesRegex(ValueError, "CLAUDE.md"):
                pack_project(root, [p for p in items if p != "CLAUDE.md"],
                             Path(tmp)/"bad.zip")

    def test_sensitive_paths_and_nonempty_env_secret_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"source"
            items = fixture(root)
            for extra in (".env", "data/users.json", ".git/config",
                          ".codex/auth.json", "../elsewhere.txt",
                          "src/../invalid.js", "/etc/passwd",
                          "secrets/something.json", "state/results.json",
                          "data/users.json", "config/auth.json",
                          "src//thing.js"):
                with self.subTest(extra=extra):
                    with self.assertRaises(ValueError):
                        pack_project(root, items + [extra], Path(tmp)/"bad.zip")
            (root/".env.example").write_text("SLACK_BOT_TOKEN=real-secret\n")
            with self.assertRaisesRegex(ValueError, "nonempty credential"):
                pack_project(root, items, Path(tmp)/"bad.zip")

    def test_embedded_live_credential_pattern_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"source"
            paths = fixture(root)
            (root/"src/index.js").write_bytes(b"const token = 'xoxb-" +
                b"0123456789abcdefghij0123456789';\n")
            with self.assertRaisesRegex(ValueError, "embedded credentials"):
                pack_project(root, paths, Path(tmp)/"bad.zip")

    def test_symlinked_paths_and_hardlinks_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"source"
            paths = fixture(root)
            outside = Path(tmp)/"outside.txt"
            outside.write_text("private")
            (root/"src/outside.js").symlink_to(outside)
            with self.assertRaises(ValueError):
                pack_project(root, paths + ["src/outside.js"], Path(tmp)/"bad.zip")
            (root/"src/hard.js").hardlink_to(outside)
            with self.assertRaises(ValueError):
                pack_project(root, paths + ["src/hard.js"], Path(tmp)/"bad.zip")
            alias = Path(tmp)/"shortcut"
            alias.symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                pack_project(alias, paths, Path(tmp)/"bad.zip")

    def test_tamper_and_unexpected_restored_file_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"source"
            paths = fixture(root)
            bundle = Path(tmp)/"capsule.zip"
            pack_project(root, paths, bundle)
            dest = Path(tmp)/"recipient"
            restore_project(bundle, dest)
            (dest/"src/index.js").write_text("FORGED")
            with self.assertRaisesRegex(ValueError, "mismatch"):
                verify_restored(bundle, dest)
            (dest/"src/index.js").write_text("console.log('synthetic test')\n")
            (dest/"unexpected.txt").write_text("unexpected")
            with self.assertRaisesRegex(ValueError, "unexpected or missing"):
                verify_restored(bundle, dest)

    def test_unsafe_zip_entries_and_corrupt_hash_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"source"
            paths = fixture(root)
            bundle = Path(tmp)/"capsule.zip"
            pack_project(root, paths, bundle)
            fake = Path(tmp)/"evil.zip"
            with zipfile.ZipFile(bundle) as source, zipfile.ZipFile(fake, "w") as dest:
                for n in source.namelist():
                    dest.writestr(n, source.read(n))
                dest.writestr("../escape.txt", b"OWNED")
            with self.assertRaisesRegex(ValueError, "unexpected capsule member"):
                verify_capsule(fake)
            corrupt = Path(tmp)/"wrong.zip"
            with zipfile.ZipFile(bundle) as source, zipfile.ZipFile(corrupt, "w") as dest:
                for n in source.namelist():
                    data = source.read(n)
                    if n == "files/src/index.js":
                        data = b"FORGED"
                    dest.writestr(n, data)
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                verify_capsule(corrupt)

    def test_no_overwrite_and_cli_independent_subprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"source"
            paths = fixture(root)
            pathlist = Path(tmp)/"list.txt"
            pathlist.write_text("\n".join(paths) + "\n")
            bundle = Path(tmp)/"one.zip"
            base = [sys.executable, "-m", "workledger.project_capsule"]
            built = subprocess.run(
                base + ["pack", str(root), str(bundle), "--paths-file", str(pathlist)],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(built.stdout)["files"], len(paths))
            with self.assertRaises(FileExistsError):
                pack_project(root, paths, bundle)
            restored = Path(tmp)/"restored"
            subprocess.run(base + ["restore", str(bundle), str(restored)],
                           capture_output=True, text=True, check=True)
            checked = subprocess.run(
                base + ["verify-restore", str(bundle), str(restored)],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(checked.stdout)["status"],
                             "VERIFIED_PROJECT_RESTORED_OFFLINE")
            with self.assertRaises(FileExistsError):
                restore_project(bundle, restored)


if __name__ == "__main__":
    unittest.main()
