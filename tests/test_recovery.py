import tempfile
import unittest
from pathlib import Path
from workledger.recovery import checkpoint, recover

class RecoveryTests(unittest.TestCase):
    def test_continuation(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "work.owlpack"
            checkpoint("Ship OWL", [{"id": "one", "title": "Pack", "status": "done"}, {"id": "two", "title": "Test", "status": "in_progress"}], path)
            result = recover(path)
            self.assertEqual(result["completed"], 1)
            self.assertEqual([s["id"] for s in result["remaining"]], ["two"])

    def test_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "work.owlpack"
            with self.assertRaises(ValueError):
                checkpoint("task", [{"id": "a", "title": "A", "status": "done"}, {"id": "a", "title": "B", "status": "pending"}], path)

    def test_wrong_schema(self):
        from workledger.portable import pack
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "work.owlpack"
            pack({"schema": "different", "task": "x", "steps": []}, path)
            with self.assertRaises(ValueError):
                recover(path)

if __name__ == "__main__":
    unittest.main()
