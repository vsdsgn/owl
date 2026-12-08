"""Actual Hermes v0.21.6 SessionDB import/resume acceptance on a disposable DB.

GitHub Actions checks out the pinned public Hermes source, WITHOUT a model key.
This script calls the actual native Hermes SessionDB importer and then opens
the same DB in another Python process to validate Hermes' model-facing resume
history. It never invokes an agent, launches a gateway or contacts a provider.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from workledger.assets import pack_bundle
from workledger.hermes_bridge import (
    STAGING_APPROVAL, import_to_hermes_session_db, prepare_hermes_import,
)


def synthetic_envelope():
    return {
        "schema": "owl-context-envelope-1",
        "goal": "Continue a synthetic OWL task inside Hermes",
        "source": "synthetic-ci",
        "messages": [
            {"role": "user", "content": "Review a made-up layout."},
            {"role": "assistant", "content": "First pass: synthetic."},
            {"role": "user", "content": "Continue reviewing without tool execution."},
        ],
        "tool_events": [], "attachments": [],
    }


def projected(conversation):
    return [
        {"role": msg["role"], "content": msg["content"]}
        for msg in conversation
    ]


def verify_reopened(db_path, session_id, expected_path):
    from hermes_state import SessionDB

    expected = json.loads(Path(expected_path).read_text(encoding="utf-8"))
    db = SessionDB(db_path=Path(db_path))
    try:
        exported = db.export_session(session_id)
        assert exported is not None, "native Hermes import not persistent"
        assert projected(exported["messages"]) == expected, "persisted transcript altered"
        # This is the same native model-facing projection used by Hermes' resume
        # machinery, not a generic JSON reader.
        resumed = db.get_messages_as_conversation(session_id)
        assert projected(resumed) == expected, "Hermes model resume projection mismatch"
        # Exercise Hermes' actual CLI oneshot resume resolver. This restores
        # history but deliberately never calls _run_agent() or any model API.
        from hermes_cli.oneshot import _load_resume_target
        resolved, cli_history, session_meta = _load_resume_target(db, session_id)
        assert resolved == session_id and session_meta, "Hermes CLI cannot resolve imported session"
        assert projected(cli_history) == expected, "Hermes CLI resume dropped OWL messages"
        print(json.dumps({
            "verified": True, "session_id": session_id,
            "messages": len(resumed), "resume_projection_verified": True,
            "hermes_cli_resume_verified": True,
            "real_model_calls": 0,
        }))
    finally:
        db.close()


def run():
    from hermes_state import SessionDB

    with tempfile.TemporaryDirectory(prefix="owl-hermes-native-e2e-") as td:
        root = Path(td) / "owl-hermes-staging"
        workspace = root / "workspace"
        workspace.mkdir(parents=True)
        source = synthetic_envelope()
        plan = prepare_hermes_import(source, cwd=str(workspace), profile="owl-staging")
        db_path = root / "state.db"
        db = SessionDB(db_path=db_path)
        try:
            first = import_to_hermes_session_db(
                db, plan, staging_approval=STAGING_APPROVAL
            )
            second = import_to_hermes_session_db(
                db, plan, staging_approval=STAGING_APPROVAL
            )
            assert first["already_imported"] is False
            assert second["already_imported"] is True
            assert first["session_id"] == second["session_id"]
            assert first["messages_verified"] == len(source["messages"])
            assert first["operator_resume_required"] is True
            assert first["model_inference_performed"] is False
            assert db.find_foreign_import(plan["origin"]) == first["session_id"]
        finally:
            db.close()

        # Exercise the installed OWL CLI entrypoint against the same genuine
        # Hermes test database. The archive contains only synthetic text.
        archive = root / "source.owlpack"
        pack_bundle(source, {}, archive)
        argv = [
            sys.executable, "-m", "workledger.hermes_cli",
            "preview", str(archive), "--staging-root", str(root),
        ]
        preview = subprocess.run(argv, check=True, capture_output=True,
                                 text=True, env=os.environ.copy())
        assert json.loads(preview.stdout)["writes_performed"] is False
        imp = subprocess.run([
            sys.executable, "-m", "workledger.hermes_cli",
            "import-staging", str(archive), "--staging-root", str(root),
            "--confirm-isolated-import",
        ], check=True, capture_output=True, text=True, env=os.environ.copy())
        cli_receipt = json.loads(imp.stdout)
        assert cli_receipt["already_imported"] is True
        assert cli_receipt["session_id"] == first["session_id"]
        assert cli_receipt["real_model_calls"] == 0

        expected_path = root / "expected.json"
        expected_path.write_text(
            json.dumps(plan["messages"]), encoding="utf-8"
        )
        child = subprocess.run(
            [sys.executable, __file__, "verify", str(db_path),
             first["session_id"], str(expected_path)],
            check=True, capture_output=True, text=True,
            env=os.environ.copy(),
        )
        report = json.loads(child.stdout)
        assert report["resume_projection_verified"]
        assert report["hermes_cli_resume_verified"]
        assert report["real_model_calls"] == 0
        print("HERMES_NATIVE_STAGING_E2E_PASS")
        print(json.dumps({
            "imported": True, "idempotent": True,
            "read_back_in_another_process": True,
            "hermes_model_facing_resume_projection": True,
            "hermes_cli_resume_resolver": True,
            "owl_hermes_cli_staging_import": True,
            "real_model_calls": 0,
            "production_db_touched": False,
        }))


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "verify":
        verify_reopened(*sys.argv[2:])
    elif len(sys.argv) == 1:
        run()
    else:
        raise SystemExit("unrecognized test command")
