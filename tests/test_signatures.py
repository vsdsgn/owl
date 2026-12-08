import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from workledger.portable import pack
from workledger.signatures import sign_checkpoint, verify_checkpoint

class SignatureTests(unittest.TestCase):
    def _keypair(self, directory, prefix):
        key, public = directory / (prefix + ".pem"), directory / (prefix + ".pub.pem")
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(key)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(public)], check=True, capture_output=True)
        key.chmod(0o600)
        return key, public

    def test_sign_verify_and_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key, public = self._keypair(root, "main")
            archive, sidecar = root / "context.owlpack", root / "context.owlpack.sig"
            pack({"task": "synthetic"}, archive)
            receipt = sign_checkpoint(archive, key, sidecar)
            self.assertEqual(receipt["algorithm"], "Ed25519")
            self.assertTrue(verify_checkpoint(archive, public, sidecar)["verified"])
            pack({"task": "modified"}, archive)
            with self.assertRaises(ValueError):
                verify_checkpoint(archive, public, sidecar)

    def test_wrong_public_key_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key, _ = self._keypair(root, "main")
            _, wrong = self._keypair(root, "wrong")
            archive, sidecar = root / "c.owlpack", root / "c.sig"
            pack({"hello": "world"}, archive)
            sign_checkpoint(archive, key, sidecar)
            with self.assertRaises(ValueError):
                verify_checkpoint(archive, wrong, sidecar)

    def test_private_key_permissions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key, _ = self._keypair(root, "main")
            archive = root / "c.owlpack"
            pack({"task": "test"}, archive)
            key.chmod(0o644)
            with self.assertRaises(PermissionError):
                sign_checkpoint(archive, key, root / "c.sig")

if __name__ == "__main__":
    unittest.main()
