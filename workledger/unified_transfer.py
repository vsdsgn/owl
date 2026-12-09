"""One-file OWL project + opt-in visible native session projections.

Self-contained .owltransfer archive. Project bytes remain separate from
redacted visible conversation projections. Never claims native session resume,
never stores raw native histories/databases or credentials, and never executes tools.
"""
import argparse
import os
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

from .auto_cli import (
    export_project, verify_export, import_project, _verify_import,
    TARGETS
)
from .native_session_auto import (
    discover, export_session, inspect_session, import_context, CONTEXT_INSTRUCTIONS, ALL_SOURCE_FORMATS
)
from .portable import _decode, canonical, digest
from .assets import unpack_bundle
from .history_text import MAX_HISTORY_BYTES, original_messages

SCHEMA = "owl-unified-local-transfer-1"
READY_SCHEMA = "owl-unified-ready-1"
IMPORT_SCHEMA = "owl-unified-local-import-2"
MANIFEST = "manifest.json"
READY = "READY.json"
PROJECT = "project.owlproject"
MAX_SESSIONS = 128
MAX_ARCHIVE_SIZE = 96 * 1024 * 1024
MAX_MEMBER = 36 * 1024 * 1024
MAX_MEMBER_SUM = 80 * 1024 * 1024


def _archive_bytes(path):
    path = Path(path)
    if path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("OWL transfer must be a regular local file")
    if path.stat().st_size > MAX_ARCHIVE_SIZE:
        raise ValueError("OWL transfer exceeds bounded archive limit")
    result = {}
    try:
        with zipfile.ZipFile(path, "r") as archive:
            entries = archive.infolist()
            if not 2 <= len(entries) <= MAX_SESSIONS + 3:
                raise ValueError("unexpected archive file count")
            total = 0
            for item in entries:
                if (item.filename in result or item.is_dir() or
                        (item.filename not in (PROJECT, MANIFEST, READY) and
                         not (item.filename.startswith("sessions/") and
                              item.filename.endswith(".owlpack") and
                              len(item.filename) == len("sessions/") + 20 + len(".owlpack") and
                              all(c in "0123456789abcdef" for c in item.filename[9:29]))) or
                        item.file_size > MAX_MEMBER):
                    raise ValueError("unexpected transfer archive member")
                total += item.file_size
                if total > MAX_MEMBER_SUM:
                    raise ValueError("transfer uncompressed size exceeds bounds")
                data = archive.read(item, pwd=None)
                if len(data) != item.file_size:
                    raise ValueError("transfer member truncated")
                result[item.filename] = data
    except (zipfile.BadZipFile, EOFError, RuntimeError) as exc:
        raise ValueError("invalid OWL transfer archive") from exc
    return result


def verify_transfer(archive):
    files = _archive_bytes(archive)
    if not {MANIFEST, READY, PROJECT}.issubset(files):
        raise ValueError("transfer archive missing required files")
    manifest = _decode(files[MANIFEST])
    ready = _decode(files[READY])
    if (not isinstance(manifest, dict) or
            set(manifest) != {
                "schema", "project_sha256", "sessions", "native_session_resumed",
                "credentials_transferred", "tool_state_transferred",
                "source_files_auto_selected", "network_calls",
                "unexported_compressed_codex_sessions", "unexported_other_sessions",
            } or manifest["schema"] != SCHEMA or
            manifest["native_session_resumed"] is not False or
            manifest["credentials_transferred"] is not False or
            manifest["tool_state_transferred"] is not False or
            manifest["source_files_auto_selected"] is not True or
            manifest["network_calls"] != 0 or
            type(manifest["unexported_compressed_codex_sessions"]) is not int or
            manifest["unexported_compressed_codex_sessions"] < 0 or
            type(manifest["unexported_other_sessions"]) is not int or
            manifest["unexported_other_sessions"] < 0 or
            not isinstance(manifest["sessions"], list) or
            len(manifest["sessions"]) > MAX_SESSIONS):
        raise ValueError("invalid unified transfer manifest")
    expected = {PROJECT, MANIFEST, READY}
    for session in manifest["sessions"]:
        if (not isinstance(session, dict) or
                set(session) != {"id", "agent", "path", "sha256",
                                 "messages", "redactions", "omitted_count"} or
                session["agent"] not in ALL_SOURCE_FORMATS or
                not isinstance(session["id"], str) or
                len(session["id"]) != 20 or
                session["path"] != f"sessions/{session['id']}.owlpack"):
            raise ValueError("invalid transfer session listing")
        expected.add(session["path"])
        if (session["path"] not in files or
                digest(files[session["path"]]) != session["sha256"]):
            raise ValueError("session digest mismatch")
        with tempfile.TemporaryDirectory(prefix=".owl-ver-session-") as temp:
            p = Path(temp) / "source.owlpack"
            p.write_bytes(files[session["path"]])
            check = inspect_session(p)
        if check["source_agent"] != session["agent"] or check["messages"] != session["messages"]:
            raise ValueError("session context archive mismatch")
        if (type(session["redactions"]) is not int or
                type(session["omitted_count"]) is not int):
            raise ValueError("session loss counter invalid")
    if (len(expected) != len(manifest["sessions"]) + 3 or
            any(type(x["messages"]) is not int or x["messages"] < 0 or
                x["redactions"] < 0 or x["omitted_count"] < 0
                for x in manifest["sessions"])):
        raise ValueError("duplicated sessions or invalid loss counts")
    if set(files) != expected:
        raise ValueError("unexpected or missing transfer content")
    if (digest(files[PROJECT]) != manifest["project_sha256"] or
            ready != {
                "schema": READY_SCHEMA,
                "manifest_sha256": digest(files[MANIFEST]),
                "files": {name: digest(data) for name, data in files.items()
                          if name != READY},
                "network_permitted": False,
            }):
        raise ValueError("transfer outer integrity mismatch")
    with tempfile.TemporaryDirectory(prefix=".owl-ver-project-") as temp:
        p = Path(temp) / PROJECT
        p.write_bytes(files[PROJECT])
        project = verify_export(p)
    return {
        "status": "VERIFIED_UNIFIED_OWL_TRANSFER",
        "project_files": project["source_files"],
        "project_excluded_counts": project['excluded_counts'],
        "redacted_sessions": len(manifest["sessions"]),
        "visible_messages": sum(s["messages"] for s in manifest["sessions"]),
        "sessions_without_visible_messages": sum(s['messages']==0 for s in manifest['sessions']),
        "redaction_count": sum(s["redactions"] for s in manifest["sessions"]),
        "omitted_records_or_blocks": sum(s["omitted_count"] for s in manifest["sessions"]),
        "unexported_compressed_codex_sessions": manifest["unexported_compressed_codex_sessions"],
        "unexported_other_sessions": manifest["unexported_other_sessions"],
        "native_session_migrated": False,
        "credentials_transferred": False,
        "network_calls": 0,
        "archive_sha256": digest(Path(archive).read_bytes()),
    }


def export_transfer(project, output, goal, *,
                    acknowledge_private_history=False, max_sessions=MAX_SESSIONS,
                    source_agent=None, claude_log=None):
    if acknowledge_private_history is not True:
        raise ValueError("explicit private-history acknowledgement required")
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 1000:
        raise ValueError("bounded continuation goal required")
    target = Path(output).absolute()
    if target.suffix != ".owltransfer" or target.exists() or target.is_symlink():
        raise ValueError("new .owltransfer destination required")
    if not target.parent.is_dir():
        raise ValueError("destination parent must exist")
    if not 1 <= max_sessions <= MAX_SESSIONS:
        raise ValueError("unsupported max_sessions")
    if source_agent not in (None,'codex'):
        raise ValueError('only explicit Codex source filtering is supported')
    if source_agent is not None and claude_log is not None:
        raise ValueError('choose either a Claude Code log or the Codex project index')
    source_files = None
    previous_project = None
    if claude_log is not None:
        from .resource_inventory import _path

        path, previous_project = claude_log
        path = _path(path)
        if path.is_relative_to(Path(project).resolve()):
            raise ValueError('choose the Claude Code log outside the project folder')
        source_files = [path]
        found = {'total': 1, 'ignored': {}, 'sessions': [
            {'id': digest(('claude:'+str(path.resolve())).encode())[:20], 'agent': 'claude'}]}
    elif source_agent == 'codex':
        from .codex_project_source import project_files
        source_files = project_files(project)
        found = {'total':len(source_files),'ignored':{},'sessions':[
            {'id':digest(('codex:'+str(p.resolve())).encode())[:20],'agent':'codex'} for p in source_files]}
    else:
        found = discover(project)
    if found["total"] > max_sessions:
        raise ValueError("project has more matching sessions than max_sessions; narrow source")
    with tempfile.TemporaryDirectory(prefix=".owl-transfer-", dir=target.parent) as temp:
        stage = Path(temp)
        static = stage / PROJECT
        export_project(project, static)
        members = {PROJECT: static.read_bytes()}
        sessions = []
        for index, item in enumerate(found["sessions"]):
            session = stage / f"session-{item['id']}.owlpack"
            if source_files is not None:
                from .native_session_auto import export_file_session
                result = export_file_session(project,source_files[index],item['agent'],goal,session,
                                             acknowledge_private_history=True,
                                             preserve_empty=claude_log is None,previous_project=previous_project)
            else:
                result = export_session(project,item['id'],goal,session,acknowledge_private_history=True)
            name = f"sessions/{item['id']}.owlpack"
            content = session.read_bytes()
            members[name] = content
            sessions.append({
                "id": item["id"], "agent": item["agent"],
                "path": name, "sha256": digest(content),
                "messages": result["messages"],
                "redactions": result["redaction_count"],
                "omitted_count": sum(result["omitted_native_records_or_blocks"].values()),
            })
        manifest = {
            "schema": SCHEMA,
            "project_sha256": digest(members[PROJECT]),
            "sessions": sessions,
            "native_session_resumed": False,
            "credentials_transferred": False,
            "tool_state_transferred": False,
            "source_files_auto_selected": True,
            "unexported_compressed_codex_sessions": found["ignored"].get(
                "compressed_codex_sessions_not_supported", 0),
            "unexported_other_sessions": found["ignored"].get(
                "oversized_or_unsupported", 0),
            "network_calls": 0,
        }
        members[MANIFEST] = canonical(manifest)
        ready = {"schema": READY_SCHEMA,
                 "manifest_sha256": digest(members[MANIFEST]),
                 "files": {name: digest(blob) for name, blob in members.items()},
                 "network_permitted": False}
        members[READY] = canonical(ready)
        temp_zip = stage / "transfer.zip"
        with zipfile.ZipFile(temp_zip, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=6, allowZip64=False) as archive:
            for name in sorted(members):
                archive.writestr(name, members[name])
        if temp_zip.stat().st_size > MAX_ARCHIVE_SIZE:
            raise ValueError("transfer size exceeds cap")
        # Verify the entire transfer before publishing its immutable name.
        result = verify_transfer(temp_zip)
        os.link(temp_zip, target)
    return {**result, "archive": str(target),
            "status": "UNIFIED_STATIC_PROJECT_AND_VISIBLE_HISTORY_EXPORTED"}


def _project_history(files, manifest):
    """Derive the in-project reference from verified source archive bytes."""
    if not manifest["sessions"]:
        return None
    rows = []
    total = 0
    with tempfile.TemporaryDirectory(prefix=".owl-project-history-") as temp:
        source = Path(temp) / "session.owlpack"
        for item in sorted(manifest["sessions"], key=lambda s: s["id"]):
            source.write_bytes(files[item["path"]])
            envelope, _, _ = unpack_bundle(source)
            row = {"portable_session_id": item["id"],
                   "source": envelope["source"], "goal": envelope["goal"],
                   "messages": original_messages(envelope)}
            total += len(canonical(row))
            if total > MAX_HISTORY_BYTES: raise ValueError('project history exceeds 32MiB context limit')
            rows.append(row)
    content = canonical({"schema": "owl-project-history-1", "sessions": rows,
                         "native_session_resumed": False})
    if len(content) > MAX_HISTORY_BYTES:
        raise ValueError("project history exceeds 32MiB context limit")
    return content


def _verify_import(archive, destination):
    transfer = verify_transfer(archive)
    files = _archive_bytes(archive)
    manifest = _decode(files[MANIFEST])
    dest = Path(destination).absolute()
    if not dest.is_dir() or dest.is_symlink():
        raise ValueError("unavailable import destination")
    if set(p.name for p in dest.iterdir()) != {"project", "sessions", "receipt.json"}:
        raise ValueError("unexpected import inventory")
    receipt = _decode((dest / "receipt.json").read_bytes())
    linked = receipt.get("schema") == IMPORT_SCHEMA
    if (receipt != {
        "schema": IMPORT_SCHEMA if linked else SCHEMA,
        "archive_sha256": transfer["archive_sha256"],
        "target_agent": receipt.get("target_agent"),
        "session_count": len(manifest["sessions"]),
        "native_session_resumed": False, "network_calls": 0,
    } or receipt["target_agent"] not in TARGETS):
        raise ValueError("import receipt invalid")
    with tempfile.TemporaryDirectory(prefix=".owl-import-verify-") as temp:
        p = Path(temp) / PROJECT
        p.write_bytes(files[PROJECT])
        _verify_import_static = _verify_import_reference()
        _verify_import_static(p, dest / "project", history_context=(
            _project_history(files, manifest) if linked else None))
    expected = {s["id"] for s in manifest["sessions"]}
    if (dest / "sessions").is_symlink():
        raise ValueError("unsafe imported sessions directory")
    folders = {p.name for p in (dest / "sessions").iterdir()}
    if folders != expected:
        raise ValueError("session import inventory mismatch")
    for item in manifest["sessions"]:
        p = dest / "sessions" / item["id"]
        if not p.is_dir() or p.is_symlink() or set(x.name for x in p.iterdir()) != {
                "OWL_VISIBLE_HISTORY.json", "AGENTS.md" if receipt["target_agent"] not in
                ("claude", "gemini") else ("CLAUDE.md" if receipt["target_agent"] == "claude" else "GEMINI.md")}:
            raise ValueError("unsafe imported context inventory")
        entry_name = {"claude": "CLAUDE.md", "gemini": "GEMINI.md"}.get(
            receipt["target_agent"], "AGENTS.md")
        for name in (entry_name, "OWL_VISIBLE_HISTORY.json"):
            member = p / name
            if member.is_symlink() or not stat.S_ISREG(member.lstat().st_mode):
                raise ValueError("unsafe imported context file")
        if (p / entry_name).read_bytes() != CONTEXT_INSTRUCTIONS.encode("utf-8"):
            raise ValueError("imported history instructions changed")
        env = _decode((p / "OWL_VISIBLE_HISTORY.json").read_bytes())
        with tempfile.TemporaryDirectory(prefix=".owl-import-session-verify-") as tmp:
            source = Path(tmp) / "source.owlpack"
            source.write_bytes(files[item["path"]])
            original, _, _ = unpack_bundle(source)
        if env != original:
            raise ValueError("imported visible history changed")
    return {"status": "VERIFIED_UNIFIED_OWL_IMPORT",
            "target_agent": receipt["target_agent"],
            "project_files": transfer["project_files"],
            "session_contexts": len(manifest["sessions"]),
            "project_history_linked": linked and bool(manifest["sessions"]),
            "native_session_resumed": False,
            "network_calls": 0}


def _verify_import_reference():
    # Avoid a function naming collision with the external static verifier.
    from .auto_cli import _verify_import as verifier
    return verifier


def import_transfer(archive, target, destination):
    if target not in TARGETS:
        raise ValueError("unsupported target agent")
    verify_transfer(archive)
    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():
        raise FileExistsError("fresh transfer destination required")
    files = _archive_bytes(archive)
    manifest = _decode(files[MANIFEST])
    stage = Path(tempfile.mkdtemp(prefix=".owl-transfer-import-", dir=dest.parent))
    published = False
    try:
        os.chmod(stage, 0o700)
        static = stage / PROJECT
        static.write_bytes(files[PROJECT])
        import_project(static, stage / "project", target,
                       history_context=_project_history(files, manifest))
        sessions = stage / "sessions"
        sessions.mkdir(mode=0o700)
        for item in manifest["sessions"]:
            source = stage / ("session-" + item["id"] + ".owlpack")
            source.write_bytes(files[item["path"]])
            import_context(source, sessions / item["id"], target)
            source.unlink()
        static.unlink()
        receipt = {"schema": IMPORT_SCHEMA,
                   "archive_sha256": digest(Path(archive).read_bytes()),
                   "target_agent": target,
                   "session_count": len(manifest["sessions"]),
                   "native_session_resumed": False, "network_calls": 0}
        (stage / "receipt.json").write_bytes(canonical(receipt))
        result = _verify_import(archive, stage)
        os.rename(stage, dest)
        published = True
        return result
    finally:
        if not published and stage.exists():
            shutil.rmtree(stage)


def main(argv=None):
    cli = argparse.ArgumentParser(prog="owl transfer")
    cmds = cli.add_subparsers(dest="action", required=True)
    exp = cmds.add_parser("export")
    exp.add_argument("--project", required=True)
    exp.add_argument("--goal", required=True)
    exp.add_argument("--output", required=True)
    exp.add_argument("--acknowledge-private-history", action="store_true")
    exp.add_argument("--max-sessions", type=int, default=MAX_SESSIONS)
    exp.add_argument('--source-agent',choices=['codex'],help='Use only indexed Codex sessions scoped to this project')
    verify = cmds.add_parser("verify")
    verify.add_argument("archive")
    imp = cmds.add_parser("import")
    imp.add_argument("archive")
    imp.add_argument("--to", choices=TARGETS, required=True)
    imp.add_argument("--destination", required=True)
    check = cmds.add_parser("verify-import")
    check.add_argument("archive")
    check.add_argument("--destination", required=True)
    args = cli.parse_args(argv)
    if args.action == "export":
        result = export_transfer(
            args.project, args.output, args.goal,
            acknowledge_private_history=args.acknowledge_private_history,
            max_sessions=args.max_sessions,source_agent=args.source_agent)
    elif args.action == "verify":
        result = verify_transfer(args.archive)
    elif args.action == "import":
        result = import_transfer(args.archive, args.to, args.destination)
    else:
        result = _verify_import(args.archive, args.destination)
    print(canonical(result).decode("utf-8"))


if __name__ == "__main__":
    main()
