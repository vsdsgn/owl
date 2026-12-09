"""Standalone OWL multi-project -> multi-local-agent migration (no Paperclip).

Requires explicit source workspace root and each recipient. Moves supported
project files and opted-in *visible* native histories into encrypted backups
then new per-agent staging workspaces. This is not consumer SaaS account import,
task/issue object creation or native conversation/session resurrection.
"""
import argparse
import json
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path

from .auto_cli import scan_project
from .multi_recipient import apply as fanout, _targets, _check_import as verify_fanout
from .portable import canonical, _decode, digest
from .secure_backup import backup, _read_secret, _read_encrypted
from .unified_transfer import verify_transfer

SCHEMA = "owl-independent-project-library-1"
MAX_PROJECTS = 30
PROJECT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}$")
TASK_FILES = {"TASKS.md", "TODO.md", "BACKLOG.md", "TASKS.json", "tasks.json",
              "todo.md", "todo.json", "backlog.md"}


def _directory(path):
    root = Path(path).absolute()
    if root.is_symlink() or not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("source library must be an ordinary directory")
    return root


def _project_candidate(p):
    if not PROJECT_NAME.fullmatch(p.name) or p.name.endswith((".", " ")):
        return False
    if p.is_symlink() or not p.is_dir():
        return False
    # Explicit local project markers only; avoid searching all home folders
    markers = ("CLAUDE.md", "AGENTS.md", "GEMINI.md", "package.json",
               "pyproject.toml", "Cargo.toml", "go.mod", "README.md")
    return any((p / m).is_file() and not (p / m).is_symlink() for m in markers)


def _selected_sources(paths):
    if not isinstance(paths, (list, tuple)) or not 1 <= len(paths) <= MAX_PROJECTS:
        raise ValueError('select between 1 and 30 project directories')
    sources = [_directory(path).resolve() for path in paths]
    if len(set(sources)) != len(sources):
        raise ValueError('duplicate selected project')
    if any(not _project_candidate(path) for path in sources):
        raise ValueError('a selected project disappeared or is not a supported project directory')
    if any(a != b and a.is_relative_to(b) for a in sources for b in sources):
        raise ValueError('selected projects overlap; select either the parent or its nested project')
    counts = {}
    for path in sources:
        counts[path.name.casefold()] = counts.get(path.name.casefold(), 0) + 1
    mapped = {}
    for path in sorted(sources, key=str):
        # Preserve both same-named projects from different directories, without overwriting.
        name = (path.name if counts[path.name.casefold()] == 1 else
                path.name[:67] + '-' + digest(str(path).encode())[:12])
        if name.casefold() in {n.casefold() for n in mapped}:
            raise ValueError('selected project output names collide; select a narrower set')
        mapped[name] = path
    return mapped


def _inventory(sources, *, explain_exclusions=False, include_paths=False):
    projects = []
    for name, p in sources.items():
        examples = [] if explain_exclusions else None
        paths, excluded = scan_project(p, exclusion_examples=examples)
        row = {
            "name": name,
            "source_file_count": len(paths),
            "task_documents_detected": sum(1 for name in paths if
                                           Path(name).name in TASK_FILES),
            "excluded": excluded,
            "native_task_objects_migrated": False,
            "cloud_projects_created": False,
        }
        if explain_exclusions:
            row['exclusion_examples'] = examples
        if include_paths:
            row['source_path'] = str(p)
        projects.append(row)
    return projects


def inventory_selected(paths, *, explain_exclusions=False):
    projects = _inventory(_selected_sources(paths), explain_exclusions=explain_exclusions,
                          include_paths=True)
    return {'schema': SCHEMA, 'status': 'SELECTED_PROJECT_LIBRARY_INVENTORY',
            'source': None, 'projects': projects, 'project_count': len(projects),
            'ignored_non_project_entries': 0, 'uses_paperclip': False,
            'cloud_account_changes': 0, 'native_task_objects_migrated': False,
            'network_calls': 0}


def inventory(root, *, explain_exclusions=False):
    root = _directory(root)
    sources = {}
    ignored = 0
    for p in sorted(root.iterdir(), key=lambda x: x.name.lower()):
        if not _project_candidate(p):
            ignored += 1
            continue
        if len(sources) >= MAX_PROJECTS:
            raise ValueError("more than 30 identified projects: narrow the source root")
        sources[p.name] = p
    projects = _inventory(sources, explain_exclusions=explain_exclusions)
    return {
        "schema": SCHEMA, "status": "LOCAL_PROJECT_LIBRARY_INVENTORY",
        "source": str(root), "projects": projects,
        "project_count": len(projects), "ignored_non_project_entries": ignored,
        "uses_paperclip": False, "cloud_account_changes": 0,
        "native_task_objects_migrated": False, "network_calls": 0,
    }


def _output(destination):
    p = Path(destination).absolute()
    if p.exists() or p.is_symlink():
        raise FileExistsError("new library destination required")
    if p.parent.is_symlink() or not p.parent.is_dir():
        raise ValueError("library output parent must be ordinary directory")
    return p


def _check_valid_receipt(receipt, names, targets):
    if (not isinstance(receipt, dict) or
            set(receipt) != {"schema", "projects", "recipients", "backups",
                             "native_session_resumed", "external_task_objects_created",
                             "cloud_account_import_performed", "uses_paperclip",
                             "network_calls"} or receipt["schema"] != SCHEMA or
            receipt["projects"] != names or receipt["recipients"] != list(targets) or
            receipt["native_session_resumed"] is not False or
            receipt["external_task_objects_created"] is not False or
            receipt["cloud_account_import_performed"] is not False or
            receipt["uses_paperclip"] is not False or
            receipt["network_calls"] != 0 or
            not isinstance(receipt["backups"], dict) or
            set(receipt["backups"]) != set(names)):
        raise ValueError("library receipt mismatch")


def migrate(root, destination, targets, goal, passphrase, *,
            approve_destinations=False, acknowledge_private_history=False,
            acknowledge_multi_recipient_disclosure=False, project_paths=None, source_agent=None,
            claude_log=None):
    if (approve_destinations is not True or
            acknowledge_private_history is not True or
            acknowledge_multi_recipient_disclosure is not True):
        raise ValueError("explicit destination, private-history and fanout approvals required")
    recipients = _targets(targets)
    source = _directory(root) if project_paths is None else None
    target = _output(destination)
    sources = _selected_sources(project_paths) if project_paths is not None else None
    if claude_log is not None and (sources is None or len(sources) != 1):
        raise ValueError('a selected Claude Code log requires exactly one local project folder')
    roots = list(sources.values()) if sources is not None else [source]
    if any(target.resolve() == path.resolve() or target.resolve().is_relative_to(path.resolve())
           for path in roots):
        raise ValueError("library output must be outside source project workspace")
    if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 1000:
        raise ValueError("bounded project continuation goal required")
    checked = inventory_selected(project_paths) if sources is not None else inventory(source)
    if not checked["projects"]:
        raise ValueError("no supported local project directories found")
    names = [p["name"] for p in checked["projects"]]
    target.mkdir(mode=0o700)
    success = False
    try:
        (target / "backups").mkdir(mode=0o700)
        (target / "recipients").mkdir(mode=0o700)
        backup_info = {}
        for project in checked["projects"]:
            name = project["name"]
            encrypted = target / "backups" / (name + ".owlsealed")
            original = sources[name] if sources is not None else source/name
            result = backup(original, encrypted, goal, passphrase,
                            acknowledge_private_history=True,
                            **({'source_agent':source_agent} if source_agent else {}),
                            **({'claude_log':claude_log} if claude_log is not None else {}))
            fanout(encrypted, recipients, target / "recipients" / name,
                   approve_destinations=True,
                   acknowledge_multi_recipient_disclosure=True,
                   passphrase=passphrase)
            backup_info[name] = {
                "sha256": digest(encrypted.read_bytes()),
                "project_files": result["project_files"],
                "visible_sessions": result["redacted_sessions"],
                "task_documents_detected": project["task_documents_detected"],
            }
        receipt = {
            "schema": SCHEMA, "projects": names, "recipients": list(recipients),
            "backups": backup_info,
            "native_session_resumed": False,
            "external_task_objects_created": False,
            "cloud_account_import_performed": False,
            "uses_paperclip": False, "network_calls": 0,
        }
        with (target / "OWL_LIBRARY_RECEIPT.json").open("xb") as f:
            f.write(canonical(receipt))
        (target / "OWL_LIBRARY_RECEIPT.json").chmod(0o600)
        with (target / "READY.json").open("xb") as f:
            f.write(canonical({"schema": SCHEMA,
                               "receipt_sha256": digest(
                                   (target / "OWL_LIBRARY_RECEIPT.json").read_bytes()),
                               "project_count": len(names),
                               "recipient_count": len(recipients),
                               "network_calls": 0}))
        (target / "READY.json").chmod(0o600)
        success = True
        return {
            "schema": SCHEMA, "status": "PROJECT_LIBRARY_PREPARED_FOR_LOCAL_AGENTS",
            "projects": names, "recipients": list(recipients),
            "project_count": len(names), "recipient_workspaces": len(names) * len(recipients),
            "task_documents_copied": sum(p["task_documents_detected"] for p in checked["projects"]),
            "native_task_objects_created": 0,
            "cloud_accounts_changed": 0,
            "paperclip_required": False,
            "output": str(target), "network_calls": 0,
            "verify_command_required": True,
        }
    finally:
        if not success:
            shutil.rmtree(target)


def verify_library(path, passphrase):
    root = _directory(path)
    if set(p.name for p in root.iterdir()) != {
            "backups", "recipients", "OWL_LIBRARY_RECEIPT.json", "READY.json"}:
        raise ValueError("library output contains unexpected files")
    receipt = _decode((root / "OWL_LIBRARY_RECEIPT.json").read_bytes())
    projects = receipt.get("projects") if isinstance(receipt, dict) else []
    targets = receipt.get("recipients") if isinstance(receipt, dict) else []
    if not isinstance(projects, list) or not projects or any(
            not isinstance(x, str) or not PROJECT_NAME.fullmatch(x) for x in projects):
        raise ValueError("invalid library project names")
    try:
        validated_targets = _targets(targets)
    except ValueError as exc:
        raise ValueError("invalid library recipients") from exc
    _check_valid_receipt(receipt, projects, validated_targets)
    ready = _decode((root / "READY.json").read_bytes())
    if ready != {
        "schema": SCHEMA,
        "receipt_sha256": digest((root / "OWL_LIBRARY_RECEIPT.json").read_bytes()),
        "project_count": len(projects),
        "recipient_count": len(validated_targets),
        "network_calls": 0,
    }:
        raise ValueError("library completion receipt mismatch")
    if (set(p.name for p in (root / "backups").iterdir()) !=
            {name + ".owlsealed" for name in projects} or
            set(p.name for p in (root / "recipients").iterdir()) != set(projects)):
        raise ValueError("unexpected project backup/recipient inventory")
    checked_workspaces = 0
    with tempfile.TemporaryDirectory(prefix=".owl-library-verify-", dir=root.parent) as temp:
        for name in projects:
            backup_path = root / "backups" / (name + ".owlsealed")
            if digest(backup_path.read_bytes()) != receipt["backups"][name]["sha256"]:
                raise ValueError("library backup checksum changed")
            blob = _read_encrypted(backup_path, passphrase)
            private = Path(temp) / (name + ".owltransfer")
            fd = os.open(private, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
            transfer = verify_transfer(private)
            if (transfer["project_files"] != receipt["backups"][name]["project_files"] or
                    transfer["redacted_sessions"] != receipt["backups"][name]["visible_sessions"]):
                raise ValueError("library project receipt counts do not match")
            actual_root = root / "recipients" / name
            if actual_root.is_symlink() or set(p.name for p in actual_root.iterdir()) != (
                    set(validated_targets) | {"READY.json", "OWL_DISTRIBUTION_RECEIPT.json"}):
                raise ValueError("library recipient workspaces changed")
            validated = verify_fanout(backup_path, private, actual_root,
                                      validated_targets, transfer)
            checked_workspaces += len(validated["local_recipient_results"])
            private.unlink()
    return {
        "schema": SCHEMA, "status": "VERIFIED_PAPERCLIP_FREE_PROJECT_LIBRARY",
        "project_count": len(projects), "recipient_workspaces": checked_workspaces,
        "targets": list(validated_targets),
        "cloud_accounts_changed": 0, "native_task_objects_created": 0,
        "native_sessions_resumed": 0, "paperclip_required": False, "network_calls": 0,
    }


def main(argv=None):
    cli = argparse.ArgumentParser(prog="owl library")
    choices = cli.add_subparsers(dest="action", required=True)
    scan = choices.add_parser("scan")
    scan.add_argument("--root", required=True)
    migrate_cmd = choices.add_parser("migrate")
    migrate_cmd.add_argument("--root", required=True)
    migrate_cmd.add_argument("--destination", required=True)
    migrate_cmd.add_argument("--to", nargs="+", required=True)
    migrate_cmd.add_argument("--goal", required=True)
    migrate_cmd.add_argument("--approve-destinations", action="store_true")
    migrate_cmd.add_argument("--acknowledge-private-history", action="store_true")
    migrate_cmd.add_argument("--acknowledge-multi-recipient-disclosure", action="store_true")
    verify_cmd = choices.add_parser("verify")
    verify_cmd.add_argument("destination")
    args = cli.parse_args(argv)
    if args.action == "scan":
        result = inventory(args.root)
    elif args.action == "migrate":
        if not (args.approve_destinations and args.acknowledge_private_history
                and args.acknowledge_multi_recipient_disclosure):
            raise ValueError("review and explicitly approve all migration disclosures")
        result = migrate(args.root, args.destination, args.to, args.goal, _read_secret(),
                         approve_destinations=True, acknowledge_private_history=True,
                         acknowledge_multi_recipient_disclosure=True)
    else:
        result = verify_library(args.destination, _read_secret())
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
