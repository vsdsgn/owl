"""Authenticated OWL encrypted backup. Optional cryptography runtime."""
import contextlib
import importlib.util
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.secure_backup import (
    backup, restore, verify_encrypted, inspect_encrypted,
    open_bytes, seal_bytes, _read_header, MAGIC
)

PASSPHRASE = "synthetic test password - long enough 2026"
OTHER = "different but also long test password 2026"
HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None


@unittest.skipUnless(HAS_CRYPTO, "Install secure extra to run AES-GCM tests")
class SecureBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-sealed-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / "synthetic-project"
        self.project.mkdir()
        (self.project / "CLAUDE.md").write_text("# Synthetic test. No real secrets.\n")
        (self.project / "app.js").write_text(
            'const task = "synthetic-private-visible-content-2026";\n'
        )
        self.archive = self.root / "sealed.owlsealed"
        self.restored = self.root / "restored"
        self.stores = self.root / "native-stores"
        (self.stores / "claude").mkdir(parents=True)
        (self.stores / "codex").mkdir()
        self.store_patch = patch("workledger.native_session_auto._stores", return_value={
            "claude": self.stores / "claude", "codex": self.stores / "codex"
        })
        self.store_patch.start()
        self.addCleanup(self.store_patch.stop)

    def test_full_export_verify_restore_no_plain_file_remains(self):
        receipt = backup(self.project, self.archive, "Continue safely", PASSPHRASE,
                         acknowledge_private_history=True)
        self.assertEqual(receipt["status"], "ENCRYPTED_OWL_BACKUP_CREATED")
        self.assertTrue(receipt["encrypted_at_rest"])
        self.assertEqual(receipt["model_calls"], 0)
        data = self.archive.read_bytes()
        self.assertTrue(data.startswith(MAGIC))
        self.assertNotIn(b"synthetic-private-visible-content", data)
        self.assertEqual(stat.S_IMODE(self.archive.stat().st_mode), 0o600)
        self.assertEqual(inspect_encrypted(self.archive)["status"],
                         "ENCRYPTED_OWL_BACKUP_HEADER_VALID")
        checked = verify_encrypted(self.archive, PASSPHRASE)
        self.assertEqual(checked["status"],
                         "VERIFIED_AUTHENTICATED_ENCRYPTED_OWL_BACKUP")
        self.assertTrue(checked["encrypted_at_rest"])
        result = restore(self.archive, "codex", self.restored, PASSPHRASE)
        self.assertEqual(result["session_contexts"], 0)
        self.assertTrue((self.restored / "project/AGENTS.md").is_file())
        self.assertEqual((self.restored / "project/app.js").read_text(),
                         'const task = "synthetic-private-visible-content-2026";\n')
        self.assertFalse(list(self.root.glob(".owl-private-work-*")))
        self.assertFalse(list(self.root.glob("*.owltransfer")))

    def test_wrong_password_and_tamper_never_restore(self):
        backup(self.project, self.archive, "Continue", PASSPHRASE,
                         acknowledge_private_history=True)
        with self.assertRaisesRegex(ValueError, "wrong passphrase"):
            restore(self.archive, "codex", self.restored, OTHER)
        self.assertFalse(self.restored.exists())
        original = self.archive.read_bytes()
        damaged = bytearray(original)
        damaged[-7] ^= 0x08
        self.archive.write_bytes(damaged)
        with self.assertRaisesRegex(ValueError, "tampered"):
            verify_encrypted(self.archive, PASSPHRASE)
        self.assertFalse(self.restored.exists())
        self.assertFalse(list(self.root.glob(".owl-private-work-*")))

    def test_reject_overwrite_and_weak_passphrases(self):
        with self.assertRaisesRegex(ValueError, "16"):
            backup(self.project, self.archive, "Continue", "too short", acknowledge_private_history=True)
        self.assertFalse(self.archive.exists())
        with self.assertRaisesRegex(ValueError, "consent"):
            backup(self.project, self.archive, "Continue", PASSPHRASE)
        backup(self.project, self.archive, "Continue", PASSPHRASE,
                         acknowledge_private_history=True)
        original = self.archive.read_bytes()
        with self.assertRaises(FileExistsError):
            backup(self.project, self.archive, "Continue", PASSPHRASE,
                         acknowledge_private_history=True)
        self.assertEqual(self.archive.read_bytes(), original)
        restore(self.archive, "gemini", self.restored, PASSPHRASE)
        with self.assertRaises(FileExistsError):
            restore(self.archive, "gemini", self.restored, PASSPHRASE)

    def test_randomized_encryption_and_canonical_header(self):
        data = b"Synthetic plaintext with key material but no real secrets"
        a = seal_bytes(data, PASSPHRASE)
        b = seal_bytes(data, PASSPHRASE)
        self.assertNotEqual(a, b)
        self.assertEqual(open_bytes(a, PASSPHRASE), data)
        self.assertEqual(open_bytes(b, PASSPHRASE), data)
        salt, nonce, header, encrypted = _read_header(a)
        self.assertEqual(len(salt), 16)
        self.assertEqual(len(nonce), 12)
        self.assertGreater(len(encrypted), len(data))
        prefix_modified = bytearray(a)
        prefix_modified[len(header) - 2] ^= 1
        with self.assertRaises(ValueError):
            open_bytes(bytes(prefix_modified), PASSPHRASE)

    def test_cli_prompts_without_password_arguments(self):
        from workledger.public_cli import main
        output = io.StringIO()
        with patch("workledger.secure_backup.getpass.getpass",
                   side_effect=[PASSPHRASE, PASSPHRASE]), \
             contextlib.redirect_stdout(output):
            status = main(["backup", "--project", str(self.project),
                           "--goal", "Continue", "--acknowledge-private-history",
                           "--output", str(self.archive)])
        self.assertEqual(status, 0)
        receipt = json.loads(output.getvalue())
        self.assertNotIn(PASSPHRASE, output.getvalue())
        self.assertEqual(receipt["status"], "ENCRYPTED_OWL_BACKUP_CREATED")
        output = io.StringIO()
        with patch("workledger.secure_backup.getpass.getpass",
                   return_value=PASSPHRASE), \
             contextlib.redirect_stdout(output):
            status = main(["restore", str(self.archive),
                           "--to", "claude", "--destination", str(self.restored)])
        self.assertEqual(status, 0)
        self.assertNotIn(PASSPHRASE, output.getvalue())
        self.assertTrue((self.restored / "project/CLAUDE.md").exists())

    def test_encrypted_backup_contains_visible_project_history(self):
        native = self.stores / "claude" / "scoped.jsonl"
        records = [
            {"type": "user", "uuid": "1", "parentUuid": None,
             "cwd": str(self.project), "message": {
                 "role": "user", "content": "Synthetic private visible task."
             }},
            {"type": "assistant", "uuid": "2", "parentUuid": "1",
             "cwd": str(self.project), "message": {
                 "role": "assistant", "content": [
                     {"type": "text", "text": "Use a local task store"},
                     {"type": "thinking", "thinking": "internal non-visible reasoning"}
                 ]
             }},
        ]
        native.write_text("\n".join(json.dumps(row) for row in records) + "\n")
        out = backup(self.project, self.archive, "Continue", PASSPHRASE,
                     acknowledge_private_history=True)
        self.assertEqual(out["redacted_sessions"], 1)
        self.assertNotIn(b"Synthetic private visible task", self.archive.read_bytes())
        restored = restore(self.archive, "codex", self.restored, PASSPHRASE)
        self.assertEqual(restored["session_contexts"], 1)
        session_dir = next((self.restored / "sessions").iterdir())
        text = (session_dir / "OWL_VISIBLE_HISTORY.json").read_text()
        self.assertIn("Synthetic private visible task", text)
        self.assertNotIn("internal non-visible reasoning", text)
        self.assertFalse(list(self.root.glob(".owl-private-work-*")))

    def test_failed_export_cleans_private_staging(self):
        with patch("workledger.secure_backup.export_transfer",
                   side_effect=ValueError("synthetic failure")):
            with self.assertRaisesRegex(ValueError, "synthetic failure"):
                backup(self.project, self.archive, "Continue", PASSPHRASE,
                       acknowledge_private_history=True)
        self.assertFalse(self.archive.exists())
        self.assertFalse(list(self.root.glob(".owl-private-work-*")))

    def test_header_only_does_not_require_passphrase(self):
        backup(self.project, self.archive, "Continue", PASSPHRASE,
                         acknowledge_private_history=True)
        info = inspect_encrypted(self.archive)
        self.assertTrue(info["requires_passphrase_for_authentication"])
        from workledger.public_cli import main
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["verify-backup", "--header-only",
                                   str(self.archive)]), 0)
        self.assertEqual(json.loads(output.getvalue())["status"],
                         "ENCRYPTED_OWL_BACKUP_HEADER_VALID")


if __name__ == "__main__":
    unittest.main()
