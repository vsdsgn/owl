"""Portable Ed25519 signatures apply to both OWL container generations."""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from workledger.archive_validation import validate_supported_archive
from workledger.assets import ASSET_PREFIX, pack_bundle
from workledger.portable import digest
from workledger.signatures import sign_checkpoint, verify_checkpoint


def fixture(data=b"synthetic embedded attachment"):
    sha = digest(data)
    envelope = {
        "schema": "owl-context-envelope-1",
        "goal": "Sign a portable asset bundle",
        "source": "test",
        "messages": [{"role": "user", "content": "synthetic checkpoint"}],
        "tool_events": [],
        "attachments": [
            {"uri": ASSET_PREFIX + sha, "sha256": sha,
             "media_type": "application/octet-stream"}
        ],
    }
    return envelope, {sha: data}


class SignatureV2Tests(unittest.TestCase):
    def make_keys(self, root):
        key = root / "signer.key.pem"
        public = root / "signer.pub.pem"
        subprocess.run(
            ["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(key)],
            check=True, capture_output=True
        )
        key.chmod(0o600)
        subprocess.run(
            ["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(public)],
            check=True, capture_output=True
        )
        return key, public

    def test_v2_sign_verify_with_embedded_binary(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key, public = self.make_keys(root)
            original = root / "bundle.owlpack"
            sidecar = root / "bundle.owlpack.sig"
            pack_bundle(*fixture(), original)
            self.assertEqual(
                validate_supported_archive(original), "owl-asset-bundle-v2"
            )
            sign_checkpoint(original, key, sidecar)
            verified = verify_checkpoint(original, public, sidecar)
            self.assertTrue(verified["verified"])
            self.assertEqual(verified["algorithm"], "Ed25519")

    def test_valid_modified_v2_bundle_invalidates_signature(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key, public = self.make_keys(root)
            original = root / "bundle.owlpack"
            sidecar = root / "bundle.owlpack.sig"
            pack_bundle(*fixture(b"first fixture"), original)
            sign_checkpoint(original, key, sidecar)
            pack_bundle(*fixture(b"changed fixture"), original)
            self.assertEqual(
                validate_supported_archive(original), "owl-asset-bundle-v2"
            )
            with self.assertRaises(ValueError):
                verify_checkpoint(original, public, sidecar)

    def test_malformed_v2_archive_not_signable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key, _ = self.make_keys(root)
            malformed = root / "malformed.owlpack"
            with zipfile.ZipFile(malformed, "w") as archive:
                archive.writestr("bundle-manifest.json", "{}")
                archive.writestr("context.json", "{}")
            with self.assertRaises(ValueError):
                sign_checkpoint(malformed, key, root / "bad.sig")
            self.assertFalse((root / "bad.sig").exists())

    def test_unsupported_zip_archive_not_signable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key, _ = self.make_keys(root)
            unsupported = root / "random.zip"
            with zipfile.ZipFile(unsupported, "w") as archive:
                archive.writestr("secrets.txt", "should not be OWL")
            with self.assertRaises(ValueError):
                sign_checkpoint(unsupported, key, root / "bad.sig")

    def test_v2_cli_sign_verify_across_processes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key, public = self.make_keys(root)
            archive = root / "bundle.owlpack"
            sidecar = root / "bundle.sig"
            pack_bundle(*fixture(), archive)
            subprocess.run(
                [sys.executable, "-m", "workledger.signing_cli", "sign",
                 str(archive), "--private-key", str(key),
                 "--signature", str(sidecar)],
                check=True, capture_output=True, text=True
            )
            result = subprocess.run(
                [sys.executable, "-m", "workledger.signing_cli", "verify",
                 str(archive), "--public-key", str(public),
                 "--signature", str(sidecar)],
                check=True, capture_output=True, text=True
            )
            self.assertIn('"verified": true', result.stdout)


if __name__ == "__main__":
    unittest.main()
