"""Hermes -> OWL staging-only text projection boundary tests."""
import copy
import tempfile
import unittest
from pathlib import Path

from workledger.hermes_bridge import prepare_hermes_import
from workledger.hermes_export import export_hermes_text_projection


def source():
    return {
        "schema": "owl-context-envelope-1",
        "goal": "Review synthetic layout",
        "source": "owl-qa",
        "messages": [
            {"role": "user", "content": "Synthetic user prompt"},
            {"role": "assistant", "content": "Synthetic answer"},
        ],
        "tool_events": [], "attachments": [],
    }


class FakeHermesReadDB:
    def __init__(self, td, plan):
        self.db_path = Path(td) / "owl-hermes-staging" / "state.db"
        self.plan = plan
        self.sid = "hermes-synthetic"
        self.imported_id = self.sid
        self.rows = [
            dict(row, active=1, timestamp=12345678.0, token_count=7,
                 session_id=self.sid, message_uid="dummy")
            for row in plan["messages"]
        ]
        self.meta = {"id": self.sid, "source": "owl", "parent_session_id": None}

    def find_foreign_import(self, origin):
        return self.imported_id if origin == self.plan["origin"] else None

    def get_session(self, session_id):
        return copy.deepcopy(self.meta) if session_id == self.sid else None

    def get_messages(self, session_id, include_inactive=False):
        assert include_inactive is True
        return copy.deepcopy(self.rows)


class HermesExportTests(unittest.TestCase):
    def make_db(self, td):
        plan = prepare_hermes_import(
            source(), cwd=str(Path(td) / "owl-hermes-staging" / "workspace")
        )
        return plan, FakeHermesReadDB(td, plan)

    def test_export_explicitly_reports_loss_of_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            plan, db = self.make_db(td)
            result = export_hermes_text_projection(db, plan, db.sid)
            self.assertEqual(result["envelope"]["messages"], plan["messages"])
            self.assertEqual(result["envelope"]["goal"], source()["goal"])
            self.assertIn("timestamps", result["receipt"]["metadata_not_ported"])
            self.assertFalse(result["receipt"]["tool_replay_permitted"])

    def test_refuses_semantic_metadata_loss(self):
        with tempfile.TemporaryDirectory() as td:
            for field, value in [
                ("tool_calls", [{"function": {"name": "shell"}}]),
                ("reasoning", "some hidden reasoning"),
                ("api_content", [{"type": "image_url"}]),
                ("display_metadata", {"model_only": True}),
                ("effect_disposition", "executed"),
                ("_compressed_summary", True),
                ("role", "tool"),
                ("content", [{"type": "text", "text": "multimodal"}]),
                ("active", 0),
                ("compacted", 1),
            ]:
                plan, db = self.make_db(td)
                db.rows[0][field] = value
                with self.subTest(field=field), self.assertRaises(ValueError):
                    export_hermes_text_projection(db, plan, db.sid)

    def test_refuses_unrelated_session_and_non_staging_db(self):
        with tempfile.TemporaryDirectory() as td:
            plan, db = self.make_db(td)
            db.sid = "different"
            with self.assertRaises(ValueError):
                export_hermes_text_projection(db, plan, db.sid)
            plan, db = self.make_db(td)
            db.db_path = Path(td) / "production.db"
            with self.assertRaises(PermissionError):
                export_hermes_text_projection(db, plan, db.sid)

    def test_refuses_parent_session_lineage(self):
        with tempfile.TemporaryDirectory() as td:
            plan, db = self.make_db(td)
            db.meta["parent_session_id"] = "compacted-parent"
            with self.assertRaisesRegex(ValueError, "lineage"):
                export_hermes_text_projection(db, plan, db.sid)


if __name__ == "__main__":
    unittest.main()
