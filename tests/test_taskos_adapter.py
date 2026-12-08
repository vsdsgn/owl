import tempfile
import unittest
from pathlib import Path
from workledger.taskos_adapter import taskos_to_steps, export_taskos_snapshot
from workledger.recovery import recover

class TaskOsAdapterTests(unittest.TestCase):
    def test_synthetic_taskos_snapshot(self):
        rows = [
            {"id": 101, "title": "Build UI", "done": 1, "description": "PRIVATE OMITTED", "asya": {"ui_state": "off"}},
            {"id": 102, "title": "Run E2E", "done": 0, "asya": {"ui_state": "running"}},
            {"id": 103, "title": "Need access", "done": 0, "asya": {"ui_state": "error"}},
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "taskos.owlpack"
            export_taskos_snapshot(rows, path, goal="Ship synthetic OWL integration")
            result = recover(path)
            self.assertEqual(result["completed"], 1)
            self.assertEqual([s["status"] for s in result["remaining"]], ["in_progress", "blocked"])
            self.assertNotIn("PRIVATE OMITTED", str(result))

    def test_duplicate_task_rejected(self):
        rows = [{"id": 1, "title": "A"}, {"id": 1, "title": "B"}]
        with self.assertRaises(ValueError):
            taskos_to_steps(rows)

    def test_unexpected_asya_payload_rejected(self):
        with self.assertRaises(ValueError):
            taskos_to_steps([{"id": 1, "title": "A", "asya": ["not an object"]}])

if __name__ == "__main__":
    unittest.main()
