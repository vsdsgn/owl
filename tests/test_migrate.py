import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import ASSET_PREFIX, unpack_bundle
from workledger.envelope import export_envelope
from workledger.migrate import migrate_envelope_v1
from workledger.portable import digest, unpack

class MigrationTests(unittest.TestCase):
    def test_migration_preserves_source_and_binary(self):
        payload = b"synthetic migration content"
        sha = digest(payload)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "before.owlpack"
            out = root / "after.owlpack"
            (root / sha).write_bytes(payload)
            export_envelope("Continue task", "claude", src,
                messages=[{"role": "user", "content": "Continue without replay"}],
                attachments=[{"uri": "https://example.invalid/file", "sha256": sha,
                              "media_type": "application/octet-stream"}])
            original_bytes = src.read_bytes()
            result = subprocess.run([sys.executable, "-m", "workledger.migrate_cli", str(src),
                                     str(out), "--asset-dir", str(root)], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout)["attachments"], 1)
            restored, assets, _ = unpack_bundle(out)
            self.assertEqual(assets[sha], payload)
            self.assertEqual(restored["attachments"][0]["uri"], ASSET_PREFIX + sha)
            self.assertEqual(src.read_bytes(), original_bytes)

    def test_missing_attachment_blocks(self):
        sha = digest(b"not supplied")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "v1.owlpack"
            dest = Path(tmp) / "v2.owlpack"
            export_envelope("Resume", "openai", src, attachments=[{"uri": "opaque", "sha256": sha, "media_type": "text/plain"}])
            with self.assertRaises(ValueError):
                migrate_envelope_v1(src, dest, tmp)
            self.assertFalse(dest.exists())

    def test_inplace_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "v1.owlpack"
            export_envelope("Resume", "openai", src)
            with self.assertRaises(ValueError):
                migrate_envelope_v1(src, src)
            self.assertEqual(unpack(src)[0]["schema"], "owl-context-envelope-1")

    def test_destination_overwrite_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "source.owlpack"
            dest = Path(tmp) / "existing.owlpack"
            export_envelope("Resume", "openai", src)
            dest.write_bytes(b"existing important data")
            with self.assertRaises(FileExistsError):
                migrate_envelope_v1(src, dest)
            self.assertEqual(dest.read_bytes(), b"existing important data")

    def test_no_attachment_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "v1.owlpack"
            dest = Path(tmp) / "v2.owlpack"
            export_envelope("Resume", "openai", src, messages=[{"role": "user", "content": "Hi"}])
            migrated = migrate_envelope_v1(src, dest)
            self.assertEqual(migrated["attachments"], 0)
            self.assertEqual(unpack_bundle(dest)[0]["messages"][0]["content"], "Hi")

if __name__ == "__main__":
    unittest.main()
