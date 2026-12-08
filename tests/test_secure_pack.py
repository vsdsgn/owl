import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from workledger.portable import MAX_BYTES, MANIFEST, PAYLOAD, canonical, digest, pack, unpack

class SecurePackTests(unittest.TestCase):
    def test_pack_atomic_and_private(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td)/"a.owlpack"
            pack({"x": 1}, target)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual(unpack(target)[0], {"x": 1})
            self.assertEqual(sorted(p.name for p in Path(td).iterdir()), ["a.owlpack"])

    def test_old_format_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"old.owlpack"
            data = canonical({"legacy": True})
            man = {"format":"owl-bootstrap", "version":1, "payload":PAYLOAD, "sha256":digest(data), "size":len(data)}
            with zipfile.ZipFile(p, "w") as z:
                z.writestr(MANIFEST, canonical(man))
                z.writestr(PAYLOAD, data)
            self.assertEqual(unpack(p)[0]["legacy"], True)

    def test_duplicate_zip_entry(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"dupe.owlpack"
            pack({"x": 1}, p)
            with zipfile.ZipFile(p, "a") as z:
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    z.writestr(PAYLOAD, "{}")
            with self.assertRaises(ValueError):
                unpack(p)

    def test_json_duplicate_keys_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"dupejson.owlpack"
            data = b'{"x":1,"x":2}'
            man = {"format":"owl-bootstrap", "version":1, "payload":PAYLOAD, "sha256":digest(data), "size":len(data)}
            with zipfile.ZipFile(p, "w") as z:
                z.writestr(MANIFEST, canonical(man))
                z.writestr(PAYLOAD, data)
            with self.assertRaises(ValueError):
                unpack(p)

    def test_bomb_metadata_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"bomb.owlpack"
            data = b"x" * (MAX_BYTES + 1)
            man = {"format":"owl-bootstrap", "version":1, "payload":PAYLOAD, "sha256":digest(data), "size":len(data)}
            with zipfile.ZipFile(p, "w", compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr(MANIFEST, canonical(man))
                z.writestr(PAYLOAD, data)
            with self.assertRaises(ValueError):
                unpack(p)

if __name__ == "__main__":
    unittest.main()
