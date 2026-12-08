"""Black-box acceptance tests for an independently implemented OWL v2 consumer."""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from interop.independent_consumer import consume
from workledger.assets import ASSET_PREFIX, pack_bundle
from workledger.portable import digest


def synthetic_fixture():
    payload = b"OWL independent handoff: synthetic image bytes"
    sha = digest(payload)
    envelope = {
        "schema": "owl-context-envelope-1",
        "goal": "Continue an imported design review",
        "source": "source-agent",
        "messages": [
            {"role": "user", "content": "Review the attached synthetic design"},
            {"role": "assistant", "content": "First pass completed; continue analysis",
             "extensions": {"origin": {"provider": "mock", "step": 1}}},
        ],
        "tool_events": [{
            "call_id": "mock-tool-1", "tool_name": "synthetic-inspector",
            "status": "completed", "payload": {"result": {"score": 4, "notes": ["a", "b"]}}
        }],
        "attachments": [{"uri": ASSET_PREFIX + sha, "sha256": sha,
                         "media_type": "application/octet-stream"}],
    }
    return envelope, {sha: payload}


class IndependentConsumerTests(unittest.TestCase):
    def test_independent_wire_roundtrip(self):
        envelope, assets = synthetic_fixture()
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "handoff.owlpack"
            pack_bundle(envelope, assets, source)
            restored = consume(source)
            self.assertEqual(restored["envelope"], envelope)
            self.assertEqual(restored["assets"], assets)
            self.assertFalse(restored["tool_replay_permitted"])

    def test_cross_process_cli_to_independent_consumer(self):
        envelope, assets = synthetic_fixture()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = root / "assets"
            inputs.mkdir()
            for sha, binary in assets.items():
                (inputs / sha).write_bytes(binary)
            context = root / "context.json"
            context.write_text(json.dumps(envelope), encoding="utf-8")
            archive = root / "handoff.owlpack"
            subprocess.run(
                [sys.executable, "-m", "workledger.assets_cli", "pack",
                 str(context), str(inputs), str(archive)],
                check=True, capture_output=True, text=True,
            )
            result = consume(archive)
            self.assertEqual(result["envelope"]["tool_events"][0]["payload"],
                             envelope["tool_events"][0]["payload"])
            self.assertEqual(result["assets"], assets)

    def test_independent_rejects_tampered_attachment(self):
        envelope, assets = synthetic_fixture()
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "handoff.owlpack"
            pack_bundle(envelope, assets, archive)
            with zipfile.ZipFile(archive, "r") as source:
                members = [(name, source.read(name)) for name in source.namelist()]
            with zipfile.ZipFile(archive, "w") as destination:
                for name, data in members:
                    destination.writestr(
                        name, b"changed" if name.startswith("assets/") else data
                    )
            with self.assertRaises(ValueError):
                consume(archive)

    def test_independent_rejects_duplicate_zip_entries(self):
        envelope, assets = synthetic_fixture()
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "handoff.owlpack"
            pack_bundle(envelope, assets, archive)
            with zipfile.ZipFile(archive, "a") as destination:
                destination.writestr("context.json", b"{}")
            with self.assertRaises(ValueError):
                consume(archive)

    def test_independent_rejects_mismatched_media_type(self):
        envelope, assets = synthetic_fixture()
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "handoff.owlpack"
            pack_bundle(envelope, assets, archive)
            with zipfile.ZipFile(archive, "r") as source:
                members = [(name, source.read(name)) for name in source.namelist()]
            with zipfile.ZipFile(archive, "w") as destination:
                for name, data in members:
                    if name == "bundle-manifest.json":
                        obj = json.loads(data)
                        obj["assets"][0]["media_type"] = "text/plain"
                        data = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
                    destination.writestr(name, data)
            with self.assertRaises(ValueError):
                consume(archive)

    def test_independent_rejects_unexpected_entry(self):
        envelope, assets = synthetic_fixture()
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "handoff.owlpack"
            pack_bundle(envelope, assets, archive)
            with zipfile.ZipFile(archive, "a") as destination:
                destination.writestr("../payload", b"unsafe")
            with self.assertRaises(ValueError):
                consume(archive)


if __name__ == "__main__":
    unittest.main()
