"""OWL-to-Hermes native staging session bridge tests; no real model calls."""
import copy
import tempfile
import unittest
from pathlib import Path

from workledger.hermes_bridge import (
    STAGING_APPROVAL, import_to_hermes_session_db, prepare_hermes_import,
)


def fixture():
    return {
        "schema": "owl-context-envelope-1",
        "goal": "Continue an isolated synthetic design task",
        "source": "owl-qa",
        "messages": [
            {"role": "user", "content": "Review synthetic design"},
            {"role": "assistant", "content": "First pass recorded"},
            {"role": "user", "content": "Please evaluate consistency"},
        ],
        "tool_events": [], "attachments": [],
    }


class FakeHermesDB:
    def __init__(self, root):
        self.db_path = Path(root) / "owl-hermes-staging" / "state.db"
        self._sessions = {}
        self._origins = {}
        self.calls = 0

    def import_foreign_history(self, origin, messages, *, title, cwd, profile):
        self.calls += 1
        identity = origin["foreign_session_id"]
        if identity in self._origins:
            return {"session_id": self._origins[identity], "already_imported": True}
        session_id = "fake-" + identity[:12]
        self._origins[identity] = session_id
        self._sessions[session_id] = {"messages": copy.deepcopy(messages)}
        return {"session_id": session_id, "already_imported": False}

    def export_session(self, session_id):
        return copy.deepcopy(self._sessions.get(session_id))


class HermesBridgeTests(unittest.TestCase):
    def plan(self, root, source=None):
        cwd = Path(root) / "owl-hermes-staging" / "workspace"
        return prepare_hermes_import(source or fixture(), cwd=str(cwd), profile="owl-staging")

    def test_exact_history_and_idempotent_import(self):
        with tempfile.TemporaryDirectory() as td:
            plan = self.plan(td)
            db = FakeHermesDB(td)
            first = import_to_hermes_session_db(db, plan, staging_approval=STAGING_APPROVAL)
            second = import_to_hermes_session_db(db, plan, staging_approval=STAGING_APPROVAL)
            self.assertEqual(first["session_id"], second["session_id"])
            self.assertFalse(first["already_imported"])
            self.assertTrue(second["already_imported"])
            self.assertEqual(first["messages_verified"], 3)
            self.assertFalse(first["model_inference_performed"])
            self.assertFalse(first["tool_replay_permitted"])
            self.assertTrue(first["operator_resume_required"])

    def test_rejects_auto_import_without_explicit_approval(self):
        with tempfile.TemporaryDirectory() as td:
            plan = self.plan(td)
            db = FakeHermesDB(td)
            with self.assertRaises(PermissionError):
                import_to_hermes_session_db(db, plan)
            self.assertEqual(db.calls, 0)

    def test_rejects_production_like_db_path(self):
        with tempfile.TemporaryDirectory() as td:
            plan = self.plan(td)
            db = FakeHermesDB(td)
            db.db_path = Path(td) / "state.db"
            with self.assertRaises(PermissionError):
                import_to_hermes_session_db(db, plan, staging_approval=STAGING_APPROVAL)
            self.assertEqual(db.calls, 0)

    def test_rejects_dropped_tool_evidence_and_attachments(self):
        with tempfile.TemporaryDirectory() as td:
            for mutation in ("tool_events", "attachments", "extensions", "role"):
                record = fixture()
                if mutation == "tool_events":
                    record["tool_events"] = [{
                        "call_id": "t1", "tool_name": "shell", "status": "completed",
                        "payload": {"stdout": "opaque"},
                    }]
                elif mutation == "attachments":
                    record["attachments"] = [{
                        "uri": "owl-asset:sha256:" + "a" * 64,
                        "sha256": "a" * 64, "media_type": "application/octet-stream",
                    }]
                elif mutation == "extensions":
                    record["messages"][1]["extensions"] = {"tool_use": {"name": "shell"}}
                else:
                    record["messages"][1]["role"] = "tool"
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    self.plan(td, record)

    def test_rejects_invalid_paths_and_profiles(self):
        record = fixture()
        with self.assertRaises(ValueError):
            prepare_hermes_import(record, cwd="relative")
        with self.assertRaises(ValueError):
            prepare_hermes_import(record, cwd="/tmp/test", profile="production")

    def test_plan_is_deterministic_without_creating_extra_turn(self):
        with tempfile.TemporaryDirectory() as td:
            original = fixture()
            a = self.plan(td, original)
            b = self.plan(td, original)
            self.assertEqual(a, b)
            self.assertEqual(a["messages"], original["messages"])
            self.assertEqual(len(a["origin"]["foreign_session_id"]), 64)
            self.assertFalse(a["model_inference_performed"])
            self.assertEqual(a["profile"], "owl-staging")
            self.assertEqual(original, fixture())

    def test_tampered_import_plan_rejected_before_db_write(self):
        with tempfile.TemporaryDirectory() as td:
            for mutation in ("tool", "origin", "profile", "title", "cwd"):
                plan = self.plan(td)
                if mutation == "tool":
                    plan["messages"][1]["role"] = "tool"
                elif mutation == "origin":
                    plan["origin"]["tool"] = "dangerous"
                elif mutation == "profile":
                    plan["profile"] = "production"
                elif mutation == "title":
                    plan["title"] = "Forged title"
                else:
                    plan["cwd"] = "/srv/asya/live"
                db = FakeHermesDB(td)
                with self.subTest(mutation=mutation), self.assertRaises((ValueError, PermissionError)):
                    import_to_hermes_session_db(db, plan, staging_approval=STAGING_APPROVAL)
                self.assertEqual(db.calls, 0)

    def test_detects_hermes_readback_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            plan = self.plan(td)

            class BadHermesDB(FakeHermesDB):
                def export_session(self, session_id):
                    return {"messages": [{"role": "user", "content": "corrupted"}]}

            db = BadHermesDB(td)
            with self.assertRaisesRegex(RuntimeError, "does not match"):
                import_to_hermes_session_db(db, plan, staging_approval=STAGING_APPROVAL)


if __name__ == "__main__":
    unittest.main()
