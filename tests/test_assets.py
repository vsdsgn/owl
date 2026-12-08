import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from workledger.assets import ASSET_PREFIX, pack_bundle, unpack_bundle
from workledger.portable import canonical, digest

def fixture(payload=b"portable photo fixture"):
    sha = digest(payload)
    return {
        "schema": "owl-context-envelope-1", "goal": "transfer attachment safely",
        "source": "test", "messages": [{"role": "user", "content": "inspect attachment"}],
        "tool_events": [], "attachments": [{"uri": ASSET_PREFIX + sha, "sha256": sha, "media_type": "application/octet-stream"}]
    }, {sha: payload}

class AssetBundleTests(unittest.TestCase):
    def test_roundtrip(self):
        envelope, assets = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "one.owlpack"
            pack_bundle(envelope, assets, path)
            restored, binaries, manifest = unpack_bundle(path)
            self.assertEqual(restored, envelope)
            self.assertEqual(binaries, assets)
            self.assertEqual(manifest["version"], 2)

    def test_v1_is_not_v2(self):
        from workledger.portable import pack, unpack
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.owlpack"
            pack({"legacy": True}, path)
            self.assertEqual(unpack(path)[0]["legacy"], True)
            with self.assertRaises(ValueError):
                unpack_bundle(path)

    def test_wrong_asset_hash_rejected(self):
        envelope, assets = fixture()
        sha = next(iter(assets))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pack_bundle(envelope, {sha: b"tampered"}, Path(tmp) / "bad.owlpack")

    def test_disallow_external_url(self):
        envelope, assets = fixture()
        envelope["attachments"][0]["uri"] = "https://example.org/whatever"
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pack_bundle(envelope, assets, Path(tmp) / "external.owlpack")

    def test_duplicate_references_rejected(self):
        envelope, assets = fixture()
        envelope["attachments"].append(dict(envelope["attachments"][0]))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pack_bundle(envelope, assets, Path(tmp) / "dup.owlpack")

    def test_unexpected_zip_entry_rejected(self):
        envelope, assets = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "extra.owlpack"
            pack_bundle(envelope, assets, path)
            with zipfile.ZipFile(path, "a") as archive:
                archive.writestr("../evil.txt", b"bad")
            with self.assertRaises(ValueError):
                unpack_bundle(path)

    def test_corrupt_asset_rejected(self):
        envelope, assets = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "corrupt.owlpack"
            pack_bundle(envelope, assets, path)
            with zipfile.ZipFile(path, "r") as archive:
                contents = [(n, archive.read(n)) for n in archive.namelist()]
            with zipfile.ZipFile(path, "w") as archive:
                for name, data in contents:
                    archive.writestr(name, b"bad" if name.startswith("assets/") else data)
            with self.assertRaises(ValueError):
                unpack_bundle(path)

    def test_oversized_asset_rejected(self):
        envelope, assets = fixture(b"x" * (2 * 1024 * 1024 + 1))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pack_bundle(envelope, assets, Path(tmp) / "big.owlpack")

    def test_empty_bundle_valid(self):
        envelope = {"schema": "owl-context-envelope-1", "goal": "no assets", "source": "test",
                    "messages": [], "tool_events": [], "attachments": []}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.owlpack"
            pack_bundle(envelope, {}, path)
            self.assertEqual(unpack_bundle(path)[1], {})

if __name__ == "__main__":
    unittest.main()
