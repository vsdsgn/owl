"""Offline OWL -> Hermes v0.21.6 staging session importer.

This is deliberately NOT a production import command. The only write mode
creates/uses an explicitly selected, isolated owl-hermes-staging directory.
It never starts an LLM turn, service, gateway or tool.
"""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from .archive_validation import validate_supported_archive
from .assets import unpack_bundle, pack_bundle
from .envelope import restore_envelope
from .hermes_bridge import STAGING_APPROVAL, import_to_hermes_session_db, prepare_hermes_import
from .hermes_export import export_hermes_text_projection

FORBIDDEN_PREFIXES = ("/srv/asya", "/srv/task-os", "/opt/asya", "/root/.hermes")


def _source(archive):
    version = validate_supported_archive(archive)
    if version == "owl-asset-bundle-v2":
        envelope, _assets, _manifest = unpack_bundle(archive)
    else:
        envelope = restore_envelope(archive)["envelope"]
    sha = hashlib.sha256(Path(archive).read_bytes()).hexdigest()
    return envelope, version, sha


def stage_root(path):
    if not isinstance(path, str) or not Path(path).is_absolute():
        raise ValueError("staging root must be absolute")
    root = Path(path)
    # Resolve before any write: symlink aliases to production are forbidden.
    if root.name != "owl-hermes-staging" or root.is_symlink():
        raise PermissionError("refuse non-staging or symlinked Hermes root")
    resolved = root.resolve()
    if resolved.name != "owl-hermes-staging" or str(resolved).startswith(FORBIDDEN_PREFIXES):
        raise PermissionError("Hermes staging must be outside production locations")
    return resolved


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="owl-hermes", description="Inspect or import OWL into isolated Hermes session history"
    )
    sub = parser.add_subparsers(dest="action", required=True)
    preview = sub.add_parser("preview")
    preview.add_argument("owlpack")
    preview.add_argument("--staging-root", required=True)
    imp = sub.add_parser("import-staging")
    imp.add_argument("owlpack")
    imp.add_argument("--staging-root", required=True)
    imp.add_argument("--confirm-isolated-import", action="store_true", required=True)
    exp = sub.add_parser("export-staging")
    exp.add_argument("owlpack", help="Original OWL archive to recover the goal and origin")
    exp.add_argument("--staging-root", required=True)
    exp.add_argument("--session-id", required=True)
    exp.add_argument("--output", required=True, help="New OWL v2 archive (must not exist)")
    args = parser.parse_args(argv)

    root = stage_root(args.staging_root)
    envelope, archive_format, archive_sha = _source(args.owlpack)
    plan = prepare_hermes_import(
        envelope, cwd=str(root / "workspace"),
        profile="owl-staging", archive_sha256=archive_sha
    )
    if args.action == "preview":
        print(json.dumps({
            "status": "validated-preview", "format": archive_format,
            "archive_sha256": archive_sha, "messages": len(plan["messages"]),
            "tool_replay_permitted": False, "real_model_calls": 0,
            "writes_performed": False,
        }, sort_keys=True))
        return

    if args.action == "export-staging":
        # Export is read-only to Hermes and cannot create a database.
        if not (root / "state.db").is_file():
            raise ValueError("isolated Hermes staging database does not exist")
        if not root.is_dir():
            raise PermissionError("invalid staging root")
        # This environment applies only to the invoked CLI process; never use
        # the default Hermes user profile or data directory.
        os.environ["HERMES_HOME"] = str(root / "hermes-home")
        os.environ["HOME"] = str(root / "hermes-home")
        from hermes_state import SessionDB

        db = SessionDB(db_path=root / "state.db", read_only=True)
        try:
            projected = export_hermes_text_projection(db, plan, args.session_id)
        finally:
            db.close()

        destination = Path(args.output)
        if not destination.is_absolute() or not destination.parent.is_dir():
            raise ValueError("output requires an absolute path to an existing directory")
        fd, temporary = tempfile.mkstemp(prefix=".owl-export-", suffix=".owlpack", dir=destination.parent)
        os.close(fd)
        try:
            pack_bundle(projected["envelope"], {}, temporary)
            os.chmod(temporary, 0o600)
            archive_sha = hashlib.sha256(Path(temporary).read_bytes()).hexdigest()
            # Hardlink is atomic and refuses pre-existing output, including a
            # symlink. Never expose half-written output or overwrite input.
            os.link(temporary, destination)
        finally:
            Path(temporary).unlink(missing_ok=True)
        print(json.dumps({
            "status": "hermes-staging-text-exported",
            "session_id": args.session_id,
            "archive_sha256": archive_sha,
            "messages": projected["receipt"]["messages"],
            "projection": projected["receipt"]["projection"],
            "metadata_not_ported": projected["receipt"]["metadata_not_ported"],
            "real_model_calls": 0,
            "production_db_touched": False,
        }, sort_keys=True))
        return

    if not root.parent.exists() or not root.parent.is_dir():
        raise ValueError("staging root parent must already exist")
    root.mkdir(mode=0o700, exist_ok=True)
    (root / "workspace").mkdir(mode=0o700, exist_ok=True)
    # Before importing Hermes itself, isolate config paths from actual Hermes
    # home. No inference, credential lookup, or network transport is invoked.
    testing_home = root / "hermes-home"
    testing_home.mkdir(mode=0o700, exist_ok=True)
    os.environ["HERMES_HOME"] = str(testing_home)
    os.environ["HOME"] = str(testing_home)
    from hermes_state import SessionDB

    db = SessionDB(db_path=root / "state.db")
    try:
        result = import_to_hermes_session_db(
            db, plan, staging_approval=STAGING_APPROVAL
        )
    finally:
        db.close()
    print(json.dumps({
        "status": "hermes-staging-history-imported",
        "session_id": result["session_id"],
        "already_imported": result["already_imported"],
        "messages_verified": result["messages_verified"],
        "operator_resume_required": True,
        "real_model_calls": 0, "production_db_touched": False,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
