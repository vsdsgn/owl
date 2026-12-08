"""Pending continuation must preserve and reject user-modified workspaces."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.native_continuation import inspect_pending, main, prepare
from workledger.unified_transfer import export_transfer


class PendingWorkspaceIntegrityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(
            prefix="owl-pending-integrity-", dir=Path(__file__).resolve().parent
        )
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        project = self.root / "source"
        project.mkdir()
        (project / "tickets.py").write_bytes(b"def ticket(n): return n\n")
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        archive = self.bundle / "source.owltransfer"
        self.destination = self.bundle / "run"
        with patch("workledger.native_session_auto._stores", return_value={
            "codex": self.root / "empty-codex",
            "claude": self.root / "empty-claude",
        }):
            export_transfer(project, archive, "Continue", acknowledge_private_history=True)
        prepare(archive, "claude", self.destination, "Continue",
                acknowledge_private_history=True)
        self.workspace = self.destination / "workspace"
        self.assertEqual(inspect_pending(self.bundle)["status"],
                         "VERIFIED_PENDING_CONTINUATION")

    def _snapshot(self):
        return {
            path.relative_to(self.bundle): path.read_bytes()
            for path in self.bundle.rglob("*") if path.is_file()
        }

    def _assert_rejected_and_preserved(self):
        before = self._snapshot()
        for path in (self.bundle, self.destination):
            for approved in (False, True):
                with self.subTest(path=path.name, approved=approved), \
                     patch("workledger.native_continuation.run", return_value={}) as execute, \
                     patch("workledger.native_continuation._run_native") as model, \
                     contextlib.redirect_stdout(io.StringIO()):
                    try:
                        with self.assertRaises(ValueError):
                            if approved:
                                main(["pending", str(path), "--approve-model-call",
                                      "--approve-workspace-write"])
                            else:
                                inspect_pending(path)
                    finally:
                        self.assertEqual(self._snapshot(), before)
                        self.assertFalse((self.destination / "evidence").exists())
                        model.assert_not_called()
                        execute.assert_not_called()

    def test_changed_existing_file_is_rejected_and_preserved(self):
        (self.workspace / "tickets.py").write_bytes(
            b"def ticket(n): return n + 1\n# User's unfinished edit\n"
        )
        self._assert_rejected_and_preserved()

    def test_added_file_is_rejected_and_preserved(self):
        (self.workspace / "user_notes.txt").write_bytes(b"Keep this unfinished work.\n")
        self._assert_rejected_and_preserved()
