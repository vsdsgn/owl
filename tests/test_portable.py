import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from workledger.portable import pack, unpack

class PortableTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.owlpack"
            value = {"task": "synthetic handoff", "history": [{"role": "user", "content": "hello"}]}
            pack(value, path)
            self.assertEqual(unpack(path)[0], value)

    def test_tamper(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.owlpack"
            pack({"ok": True}, path)
            with zipfile.ZipFile(path, "a") as archive:
                archive.writestr("extra.txt", "untrusted")
            with self.assertRaises(ValueError):
                unpack(path)

    def test_non_object(self):
        with self.assertRaises(ValueError):
            pack([], "/tmp/should-not-exist.owlpack")

if __name__ == "__main__":
    unittest.main()
