"""Paperclip-free OWL local fan-out: one archive -> multiple recipient workspaces.

Does not call remote consumer accounts or APIs. A recipient name here means
a *local fresh agent-compatible workspace*, NOT a vendor's chat web account.
All private-history outputs require explicit multi-recipient consent.
"""
import argparse
import json
import os
import shutil
import stat
import tempfile
from pathlib import Path

from .auto_cli import TARGETS
from .portable import canonical, _decode, digest
from .secure_backup import _read_encrypted, _read_secret, inspect_encrypted
from .unified_transfer import import_transfer, verify_transfer

SCHEMA = "owl-local-fanout-1"
RECEIPT = "OWL_DISTRIBUTION_RECEIPT.json"
READY = "READY.json"

# These are properties of the *implementation*, not promises about vendors.
CAPABILITIES = {
    name: {
        "destination": name,
        "type": "fresh_local_agent_workspace",
        "project_files": True,
        "redacted_visible_history_files": True,
        "native_session_resume": False,
        "cloud_chat_account_import": False,
        "external_task_objects_created": False,
        "tool_or_automation_replay": False,
        "credentials_transferred": False,
        "model_calls": 0,
    }
    for name in TARGETS
}
CLOUD_ACCOUNT_CAPABILITIES = {
    name: {
        "destination": name,
        "type": "consumer_cloud_account",
        "automatic_account_import_implemented": False,
        "native_projects_created": False,
        "conversations_restored_to_native_history": False,
        "requires_separate_authorized_adapter": True,
    }
    for name in ("chatgpt-web", "claude-web", "gemini-web")
}


def capabilities():
    return {
        "schema": SCHEMA,
        "status": "DESTINATION_CAPABILITY_MATRIX",
        "local_agent_workspaces": CAPABILITIES,
        "consumer_cloud_accounts": CLOUD_ACCOUNT_CAPABILITIES,
        "paperclip_required": False,
        "network_calls": 0,
    }


def _targets(items):
    if not isinstance(items, (tuple, list)) or not items:
        raise ValueError("at least one explicit recipient is required")
    if len(items) > len(TARGETS) or len(set(items)) != len(items):
        raise ValueError("duplicate or oversized recipient list")
    invalid = set(items) - set(TARGETS)
    if invalid:
        raise ValueError("unsupported local recipient; cloud account import is not implemented")
    return tuple(sorted(items))


def _output(path):
    path = Path(path).absolute()
    if path.exists() or path.is_symlink():
        raise FileExistsError("new destination directory required")
    if (not path.parent.is_dir() or path.parent.is_symlink() or
            not stat.S_ISDIR(path.parent.lstat().st_mode)):
        raise ValueError("recipient destination parent must be an ordinary directory")
    return path


def _archive(path):
    path = Path(path).absolute()
    if path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("source archive must be a regular file")
    if path.suffix not in (".owltransfer", ".owlsealed"):
        raise ValueError("expected OWL transfer or sealed backup file")
    return path


def plan(source, targets, destination):
    archive = _archive(source)
    recipients = _targets(targets)
    root = _output(destination)
    encrypted = archive.suffix == ".owlsealed"
    if encrypted:
        header = inspect_encrypted(archive)
        transfer = None
        status = "ENCRYPTED_FANOUT_REQUIRES_AUTHENTICATED_REVIEW"
    else:
        transfer = verify_transfer(archive)
        header = None
        status = "LOCAL_FANOUT_PLAN_VERIFIED"
    return {
        "schema": SCHEMA,
        "status": status,
        "recipients": list(recipients),
        "destination": str(root),
        "archive_encrypted": encrypted,
        "authenticated_transfer_checked": not encrypted,
        "requires_passphrase": encrypted,
        "requires_explicit_destination_approval": True,
        "requires_private_history_multi_recipient_approval": True,
        "project_files": None if transfer is None else transfer["project_files"],
        "redacted_sessions": None if transfer is None else transfer["redacted_sessions"],
        "cloud_account_import_performed": False,
        "native_sessions_resumed": False,
        "external_task_objects_created": False,
        "network_calls": 0,
        "capabilities": {k: CAPABILITIES[k] for k in recipients},
        "note": "Targets are fresh LOCAL agent workspaces; no ChatGPT/Claude/Gemini web-account writes.",
        "header_status": header["status"] if header else None,
    }


def _check_import(original_source, transfer_source, root, recipients, transfer):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("fanout directory missing or unsafe")
    expected = set(recipients) | {RECEIPT, READY}
    if set(x.name for x in root.iterdir()) != expected:
        raise ValueError("fanout directory has unexpected entries")
    receipt_path = root / RECEIPT
    ready_path = root / READY
    if receipt_path.is_symlink() or ready_path.is_symlink():
        raise ValueError("unsafe fanout receipt")
    receipt = _decode(receipt_path.read_bytes())
    expected_receipt = {
        "schema": SCHEMA,
        "source_archive_sha256": digest(_archive(original_source).read_bytes()),
        "transfer_sha256": transfer["archive_sha256"],
        "targets": list(recipients),
        "project_files": transfer["project_files"],
        "redacted_sessions": transfer["redacted_sessions"],
        "cloud_account_import_performed": False,
        "native_sessions_resumed": False,
        "paperclip_required": False,
        "network_calls": 0,
    }
    if receipt != expected_receipt:
        raise ValueError("fanout receipt mismatch")
    from .unified_transfer import _verify_import as verify_import
    results = {}
    for target in recipients:
        if (root / target).is_symlink():
            raise ValueError("symlinked recipient directory denied")
        result = verify_import(transfer_source, root / target)
        if result["target_agent"] != target:
            raise ValueError("incorrect recipient agent")
        results[target] = result["status"]
    ready = _decode(ready_path.read_bytes())
    if ready != {
        "schema": SCHEMA,
        "receipt_sha256": digest(receipt_path.read_bytes()),
        "validated_targets": list(recipients),
        "network_calls": 0,
    }:
        raise ValueError("fanout completion receipt changed")
    return {
        "schema": SCHEMA,
        "status": "VERIFIED_PAPERCLIP_FREE_LOCAL_FANOUT",
        "recipients": list(recipients),
        "destination": str(root),
        "project_files_per_recipient": transfer["project_files"],
        "visible_sessions_per_recipient": transfer["redacted_sessions"],
        "local_recipient_results": results,
        "native_sessions_resumed": False,
        "external_task_objects_created": False,
        "cloud_account_import_performed": False,
        "paperclip_required": False,
        "network_calls": 0,
    }


def apply(source, targets, destination, *, approve_destinations=False,
          acknowledge_multi_recipient_disclosure=False,
          allow_plaintext=False, passphrase=None):
    if approve_destinations is not True:
        raise ValueError("explicit destination approval required")
    archive = _archive(source)
    recipients = _targets(targets)
    output = _output(destination)
    if archive.suffix == ".owltransfer" and allow_plaintext is not True:
        raise ValueError("plaintext archives require explicit --allow-plaintext")
    with tempfile.TemporaryDirectory(prefix=".owl-fanout-private-", dir=output.parent) as temp:
        if archive.suffix == ".owlsealed":
            if not isinstance(passphrase, str):
                raise ValueError("encrypted backup requires a passphrase")
            data = _read_encrypted(archive, passphrase)
            private = Path(temp) / "archive.owltransfer"
            # owner-only tempfile, not a network or public path
            fd = os.open(private, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            transfer_path = private
        else:
            transfer_path = archive
        verified = verify_transfer(transfer_path)
        if (verified["redacted_sessions"] > 0 and
                acknowledge_multi_recipient_disclosure is not True):
            raise ValueError("explicit approval required to distribute private session histories")
        if output.exists() or output.is_symlink():
            raise FileExistsError("fanout destination appeared during preparation")
        # Exclusive creation reserves a never-overwritten destination name.
        output.mkdir(mode=0o700)
        published = False
        try:
            for name in recipients:
                import_transfer(transfer_path, name, output / name)
            receipt = {
                "schema": SCHEMA,
                "source_archive_sha256": digest(archive.read_bytes()),
                "transfer_sha256": verified["archive_sha256"],
                "targets": list(recipients),
                "project_files": verified["project_files"],
                "redacted_sessions": verified["redacted_sessions"],
                "cloud_account_import_performed": False,
                "native_sessions_resumed": False,
                "paperclip_required": False,
                "network_calls": 0,
            }
            with (output / RECEIPT).open("xb") as f:
                f.write(canonical(receipt))
            (output / RECEIPT).chmod(0o600)
            readiness = {
                "schema": SCHEMA,
                "receipt_sha256": digest((output / RECEIPT).read_bytes()),
                "validated_targets": list(recipients),
                "network_calls": 0,
            }
            # Verify every target against the original portable payload.
            # READY is written last; its presence marks completed fanout.
            for name in recipients:
                from .unified_transfer import _verify_import as verify_import
                actual = verify_import(transfer_path, output / name)
                if actual["target_agent"] != name:
                    raise ValueError("recipient verify mismatch")
            with (output / READY).open("xb") as f:
                f.write(canonical(readiness))
            (output / READY).chmod(0o600)
            published = True
            return _check_import(archive, transfer_path, output, recipients, verified)
        finally:
            if not published and output.exists():
                shutil.rmtree(output)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="owl distribute")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("capabilities")
    for command in ("plan", "apply"):
        p = commands.add_parser(command)
        p.add_argument("archive")
        p.add_argument("--to", choices=TARGETS, nargs="+", required=True)
        p.add_argument("--destination", required=True)
        if command == "apply":
            p.add_argument("--approve-destinations", action="store_true")
            p.add_argument("--acknowledge-multi-recipient-disclosure", action="store_true")
            p.add_argument("--allow-plaintext", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "capabilities":
        result = capabilities()
    elif args.action == "plan":
        result = plan(args.archive, args.to, args.destination)
    else:
        source = _archive(args.archive)
        if source.suffix == ".owlsealed" and not args.approve_destinations:
            raise ValueError("review and approve destinations before entering passphrase")
        result = apply(
            args.archive, args.to, args.destination,
            approve_destinations=args.approve_destinations,
            acknowledge_multi_recipient_disclosure=args.acknowledge_multi_recipient_disclosure,
            allow_plaintext=args.allow_plaintext,
            passphrase=_read_secret() if source.suffix == ".owlsealed" else None
        )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
