"""Opaque tool-evidence carry-forward: never replay or fabricate effects."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import pack_bundle, unpack_bundle
from workledger.inert_tool_continuation import reattach, verify
from workledger.portable import canonical, digest
from workledger.text_handoff import export_text_handoff


def input_fixture():
    return {
        "schema": "owl-context-envelope-1",
        "source": "synthetic-claude",
        "goal": "Continue synthetic review",
        "messages": [
            {"role": "user", "content": "Make a synthetic plan"},
            {"role": "assistant", "content": "Plan drafted"},
        ],
        "tool_events": [{
            "call_id": "synthetic-edit-1", "tool_name": "Edit",
            "status": "completed",
            "payload": {"argument_sha256": digest(b"fake argument"),
                        "result_sha256": digest(b"fake result")},
        }],
        "attachments": [],
    }


def sample(root):
    source = root / "original.owlpack"
    pack_bundle(input_fixture(), {}, source)
    text = root / "text-handoff"
    export_text_handoff(source, text, acknowledge_tool_loss=True)
    current, _, _ = unpack_bundle(text / "text.owlpack")
    returned = dict(current, goal="Review the synthetic plan",
                    messages=current["messages"] + [
                        {"role": "user", "content": "Review that plan"},
                        {"role": "assistant", "content": "Add validation tests"},
                    ])
    continued = root / "continued.owlpack"
    pack_bundle(returned, {}, continued)
    return text, continued


class InertEvidenceTests(unittest.TestCase):
    def test_finished_tools_preserved_without_replay(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            original, returned = sample(root)
            out = root / "result"
            result = reattach(original, returned, out,
                              acknowledge_inert_tools=True)
            self.assertEqual(result["status"],
                             "VERIFIED_INERT_TOOL_EVIDENCE_CONTINUATION")
            self.assertEqual(result["historical_tool_records"], 1)
            self.assertEqual(result["tools_executed"], 0)
            self.assertEqual(result["returned_messages"], 4)
            self.assertEqual(result, verify(out))
            archive, assets, _ = unpack_bundle(out / "continued-evidence.owlpack")
            self.assertEqual(archive["tool_events"], input_fixture()["tool_events"])
            self.assertEqual(archive["messages"][-1]["content"], "Add validation tests")
            self.assertEqual(archive["goal"], "Review the synthetic plan")
            self.assertFalse(assets)
            self.assertEqual(out.stat().st_mode & 0o077, 0)
            self.assertTrue(all(p.stat().st_mode & 0o077 == 0 for p in out.iterdir()))
            self.assertEqual((original / "source.owlpack").read_bytes(),
                             (out / "source.owlpack").read_bytes())

    def test_acknowledgement_required_before_source_read(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaisesRegex(ValueError, "explicit acknowledgement"):
                reattach(root / "missing", root / "missing.owlpack",
                         root / "should-not-exist")
            self.assertFalse((root / "should-not-exist").exists())

    def test_altered_text_prefix_rejected_without_publication(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            handoff, returned = sample(root)
            archive, _, _ = unpack_bundle(returned)
            archive["messages"][0]["content"] = "FORGED PREFIX"
            replacement = root / "forged.owlpack"
            pack_bundle(archive, {}, replacement)
            with self.assertRaisesRegex(ValueError, "prefix"):
                reattach(handoff, replacement, root / "out",
                         acknowledge_inert_tools=True)
            self.assertFalse((root / "out").exists())

    def test_unfinished_or_fabricated_target_tool_state_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            handoff, returned = sample(root)
            archive, _, _ = unpack_bundle(returned)
            archive["tool_events"] = [{
                "call_id": "new", "tool_name": "bash", "status": "completed",
                "payload": {"untrusted": True},
            }]
            forged = root / "target-tool.owlpack"
            pack_bundle(archive, {}, forged)
            with self.assertRaisesRegex(ValueError, "target tool executions"):
                reattach(handoff, forged, root / "blocked",
                         acknowledge_inert_tools=True)

    def test_resealed_merged_archive_and_ready_cannot_forge_original_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            handoff, returned = sample(root)
            out = root / "result"
            reattach(handoff, returned, out, acknowledge_inert_tools=True)
            merged = out / "continued-evidence.owlpack"
            archive, _, _ = unpack_bundle(merged)
            archive["tool_events"][0]["payload"]["result_sha256"] = "0" * 64
            changed = root / "altered.owlpack"
            pack_bundle(archive, {}, changed)
            merged.write_bytes(changed.read_bytes())
            receipt_file = out / "receipt.json"
            receipt = json.loads(receipt_file.read_text())
            receipt["continued_evidence_sha256"] = digest(merged.read_bytes())
            receipt_file.write_bytes(canonical(receipt))
            ready_file = out / "READY.json"
            ready = json.loads(ready_file.read_text())
            for name in ("continued-evidence.owlpack", "receipt.json"):
                ready["files"][name] = digest((out / name).read_bytes())
            ready_file.write_bytes(canonical(ready))
            with self.assertRaisesRegex(ValueError, "historical tool evidence changed"):
                verify(out)

    def test_cli_independent_process(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, returned = sample(root)
            output = root / "cli-result"
            base = [sys.executable, "-m", "workledger.inert_tool_continuation"]
            cmd = base + ["reattach", str(source), str(returned), str(output),
                          "--acknowledge-inert-tools"]
            completed = subprocess.run(cmd, capture_output=True, text=True, check=True)
            checked = subprocess.run(base + ["verify", str(output)],
                                     capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(completed.stdout), json.loads(checked.stdout))
            self.assertNotIn("fake argument", completed.stdout)


if __name__ == "__main__":
    unittest.main()
