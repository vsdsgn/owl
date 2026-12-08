import tempfile
import unittest
from pathlib import Path
from workledger.journal import create_journal, advance_journal, inspect_journal
from workledger.locking import journal_lock

class LockTests(unittest.TestCase):
    def test_second_worker_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "journal.owlpack"
            create_journal(path)
            with journal_lock(path):
                with self.assertRaisesRegex(RuntimeError, "active worker"):
                    advance_journal(path)
            self.assertEqual(inspect_journal(path)["next_index"], 0)

    def test_reopen_after_release(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "journal.owlpack"
            create_journal(path)
            with journal_lock(path):
                pass
            self.assertEqual(advance_journal(path)["status"], "dry_run")

if __name__ == "__main__":
    unittest.main()
