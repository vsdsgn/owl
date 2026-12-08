"""Independent OWL workspace file before/after evidence tests (offline)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.portable import canonical, digest
from workledger.workspace_patch_receipt import (
    snapshot_before, finish_after, verify_result,
)


class WorkspaceChangeTests(unittest.TestCase):
    def fixture(self, parent):
        root = parent / "workspace"
        root.mkdir()
        (root / "src").mkdir()
        (root / "src" / "modify.py").write_text("x = 1\n")
        (root / "src" / "delete.py").write_text("y = 2\n")
        (root / "src" / "unchanged.py").write_text("z = 3\n")
        paths = ["src/modify.py", "src/create.py", "src/delete.py",
                 "src/unchanged.py"]
        return root, paths

    def test_true_create_modify_delete_unchanged_and_independent_verifier(self):
        with tempfile.TemporaryDirectory() as d:
            root, paths = self.fixture(Path(d))
            base = Path(d) / "snapshot"
            result = Path(d) / "result"
            before = snapshot_before(root, paths, base)
            self.assertEqual(before["present"], 3)
            (root / "src" / "modify.py").write_text("x = 17\n")
            (root / "src" / "create.py").write_text("new = True\n")
            (root / "src" / "delete.py").unlink()
            completed = finish_after(root, base, result)
            self.assertEqual(completed["status"], "VERIFIED_WORKSPACE_FILE_HANDOFF")
            self.assertEqual((completed["modified"], completed["created"],
                              completed["deleted"], completed["unchanged"]),
                             (1, 1, 1, 1))
            self.assertEqual(completed, verify_result(result))
            for folder in (base, result, result/"snapshot", result/"after"):
                self.assertEqual(folder.stat().st_mode & 0o077, 0)
            for item in result.rglob("*"):
                self.assertEqual(item.stat().st_mode & 0o077, 0)
            entries = json.loads((result / "manifest.json").read_text())["changes"]
            self.assertEqual([x["path"] for x in entries], sorted(paths))
            self.assertEqual(
                {x["status"] for x in entries},
                {"modified", "created", "deleted", "unchanged"})
            self.assertNotIn("x = 17", (result / "manifest.json").read_text())

    def test_single_absent_parent_and_new_directory_created(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "root"
            root.mkdir()
            source = Path(d) / "before"
            result = Path(d) / "result"
            snapshot_before(root, ["nested/new.txt"], source)
            (root / "nested").mkdir()
            (root / "nested" / "new.txt").write_text("created")
            self.assertEqual(finish_after(root, source, result)["created"], 1)

    def test_invalid_paths_rejected_without_side_effects(self):
        with tempfile.TemporaryDirectory() as d:
            root, _ = self.fixture(Path(d))
            bad = ("../secrets", "/etc/passwd", "src/../modify.py", ".git/config",
                   "src//modify.py", "src/./modify.py", "src\\modify.py",
                   "src/modify.py/thing", "")
            for idx, name in enumerate(bad):
                with self.subTest(path=name):
                    output = Path(d) / ("bad-" + str(idx))
                    with self.assertRaises(ValueError):
                        snapshot_before(root, [name], output)
                    self.assertFalse(output.exists())
            with self.assertRaisesRegex(ValueError, "duplicate"):
                snapshot_before(root, ["src/modify.py", "src/modify.py"],
                                Path(d)/"duplicate")

    def test_evidence_location_outside_agent_workspace_is_mandatory(self):
        with tempfile.TemporaryDirectory() as d:
            root, paths = self.fixture(Path(d))
            with self.assertRaisesRegex(ValueError, "outside agent workspace"):
                snapshot_before(root, paths, root / "inside-evidence")
            before = Path(d) / "outside-before"
            snapshot_before(root, paths, before)
            with self.assertRaisesRegex(ValueError, "outside agent workspace"):
                finish_after(root, before, root / "result")
            self.assertFalse((root / "result").exists())
            # A writable directory reached through a symlink in an ancestor
            # must not be misclassified as outside the agent workspace.
            (root / "nested").mkdir()
            alias = Path(d) / "alias-to-workspace"
            alias.symlink_to(root, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "outside agent workspace"):
                snapshot_before(root, paths, alias / "nested" / "hidden-proof")

    def test_hardlink_sources_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root, _ = self.fixture(Path(d))
            outside = Path(d) / "other"
            outside.write_text("internal private data")
            os.link(outside, root / "src" / "hard.txt")
            with self.assertRaisesRegex(ValueError, "hardlink"):
                snapshot_before(root, ["src/hard.txt"], Path(d) / "bad-hardlink")

    def test_symlinked_parent_file_and_root_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root, paths = self.fixture(Path(d))
            outside = Path(d) / "secret"
            outside.write_text("never read me")
            (root / "src" / "link.py").symlink_to(outside)
            with self.assertRaises(ValueError):
                snapshot_before(root, ["src/link.py"], Path(d)/"badlink")
            (root / "other").symlink_to(outside.parent, target_is_directory=True)
            with self.assertRaises(ValueError):
                snapshot_before(root, ["other/secret"], Path(d)/"badparent")
            shortcut = Path(d) / "shortcut"
            shortcut.symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                snapshot_before(shortcut, paths, Path(d)/"badroot")

    def test_snapshot_inventory_and_resealed_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root, paths = self.fixture(Path(d))
            base = Path(d) / "base"
            snapshot_before(root, paths, base)
            (base / "files" / "unexpected.txt").write_text("added")
            with self.assertRaisesRegex(ValueError, "unexpected snapshot file"):
                finish_after(root, base, Path(d)/"result")
            (base / "files" / "unexpected.txt").unlink()
            entries = json.loads((base / "manifest.json").read_text())["entries"]
            present = next(i for i, e in enumerate(entries) if e["present"])
            file = base / "files" / ("%04d.txt" % present)
            file.write_text("FORGED")
            ready_file = base / "READY.json"
            ready = json.loads(ready_file.read_text())
            ready["files"]["files/%04d.txt" % present] = digest(file.read_bytes())
            ready_file.write_bytes(canonical(ready))
            with self.assertRaisesRegex(ValueError, "hash or size"):
                finish_after(root, base, Path(d)/"result")

    def test_result_tampering_even_if_ready_recomputed(self):
        with tempfile.TemporaryDirectory() as d:
            root, paths = self.fixture(Path(d))
            base, out = Path(d)/"before", Path(d)/"result"
            snapshot_before(root, paths, base)
            (root/"src"/"modify.py").write_text("safe change\n")
            finish_after(root, base, out)
            entries = json.loads((out/"manifest.json").read_text())["changes"]
            idx = next(i for i,e in enumerate(entries) if e["path"]=="src/modify.py")
            item = out/"after"/("%04d.txt"%idx)
            item.write_text("UNTRUSTED")
            ready = out/"READY.json"
            meta = json.loads(ready.read_text())
            meta["files"]["after/%04d.txt"%idx] = digest(item.read_bytes())
            ready.write_bytes(canonical(meta))
            with self.assertRaisesRegex(ValueError, "result metadata"):
                verify_result(out)

    def test_explicit_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root, paths = self.fixture(Path(d))
            snapshot = Path(d)/"snap"
            snapshot_before(root, paths, snapshot)
            with self.assertRaises(FileExistsError):
                snapshot_before(root, paths, snapshot)
            out = Path(d)/"result"
            finish_after(root, snapshot, out)
            with self.assertRaises(FileExistsError):
                finish_after(root, snapshot, out)

    def test_cli_independent_process(self):
        with tempfile.TemporaryDirectory() as d:
            root, paths = self.fixture(Path(d))
            before, after = Path(d)/"base", Path(d)/"result"
            cli = [sys.executable, "-m", "workledger.workspace_patch_receipt"]
            p = subprocess.run(cli+["before",str(root),str(before)]+paths,
                               capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(p.stdout)["status"],"VERIFIED_WORKSPACE_SNAPSHOT")
            (root/"src"/"modify.py").write_text("changed via agent\n")
            p = subprocess.run(cli+["finish",str(root),str(before),str(after)],
                               capture_output=True,text=True,check=True)
            verify = subprocess.run(cli+["verify",str(after)],
                                    capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(p.stdout), json.loads(verify.stdout))


if __name__ == "__main__":
    unittest.main()
