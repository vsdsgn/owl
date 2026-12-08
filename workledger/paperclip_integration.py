"""OWL integration for Paperclip's process adapter.

A heartbeat never executes untrusted issue text. A fixed, owner-created JSON
job may export/import files from one explicitly allowed workspace with
no LLM calls or credentials; jobs are single-shot (non-overwrite). There is
no API token lookup or implicit Paperclip task creation.
"""
import argparse
import json
import os
import stat
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .auto_cli import detect, export_project, import_project, verify_export, _verify_import, TARGETS, AGENTS
from .portable import _decode

SCHEMA = "owl-paperclip-approved-job-1"
TRANSFER_SCHEMA = "owl-paperclip-approved-job-2"
MAX_JOB = 4096


def _local(url):
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "http" or
            parsed.hostname not in ("localhost", "127.0.0.1", "::1") or
            parsed.username or parsed.password or parsed.path not in ("", "/") or
            parsed.query or parsed.fragment or
            not 1 <= (parsed.port or 80) <= 65535):
        raise ValueError("Paperclip URL must be loopback-only HTTP with no credentials")
    return url.rstrip("/")


def doctor(url="http://127.0.0.1:3106"):
    url = _local(url)
    request = urllib.request.Request(url + "/api/health",
                                     headers={"Accept": "application/json"},
                                     method="GET")
    with urllib.request.urlopen(request, timeout=3) as response:
        if response.status != 200:
            raise ValueError("Paperclip health response failed")
        raw = response.read(8192 + 1)
    if len(raw) > 8192:
        raise ValueError("oversized Paperclip health payload")
    health = _decode(raw)
    if not isinstance(health, dict) or health.get("status") != "ok":
        raise ValueError("Paperclip returned non-ready health")
    return {
        "status": "PAPERCLIP_LOCAL_REACHABLE",
        "deployment_mode": health.get("deploymentMode"),
        "deployment_exposure": health.get("deploymentExposure"),
        "api_write_authorized": False,
        "native_agent_migrated": False,
        "paperclip_agent_registered": False,
        "credentials_read": 0,
    }


def _root(path):
    p = Path(path).absolute()
    if not stat.S_ISDIR(p.lstat().st_mode):
        raise ValueError("workspace/output root must be ordinary directories")
    return p


def _child(root, name):
    if (not isinstance(name, str) or name in ("", ".", "..") or
            "/" in name or "\\" in name or name.startswith(".")):
        raise ValueError("relative direct-child name required")
    p = root / name
    if not p.parent == root:
        raise ValueError("job escaped approved root")
    return p


def approved_job(job_path, workspace, output_root):
    """One verified operator-supplied job only. No API calls to Paperclip."""
    workspace = _root(workspace)
    output_root = _root(output_root)
    if workspace == output_root or output_root.is_relative_to(workspace):
        raise ValueError("output root must be outside approved workspace")
    path = Path(job_path)
    st = path.lstat()
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or
            st.st_size > MAX_JOB or (st.st_mode & 0o022)):
        raise ValueError("approved job must be bounded ordinary file")
    data = _decode(path.read_bytes())
    if isinstance(data, dict) and data.get("schema") == TRANSFER_SCHEMA:
        if (set(data) != {
                "schema", "operation", "project", "archive", "destination",
                "source_agent", "target_agent", "explicit_operator_approval",
                "acknowledge_private_history", "goal"
            } or data["explicit_operator_approval"] is not True or
                data["acknowledge_private_history"] is not True or
                data["operation"] not in ("export-transfer", "import-transfer") or
                data["target_agent"] not in TARGETS or
                data["source_agent"] not in AGENTS or
                not isinstance(data["goal"], str) or
                not 1 <= len(data["goal"].strip()) <= 1000):
            raise ValueError("private-history job requires explicit approval and consent")
        from .unified_transfer import (
            export_transfer, import_transfer, verify_transfer,
            _verify_import as verify_transfer_import,
        )
        archive = _child(output_root, data["archive"])
        target = _child(output_root, data["destination"])
        project = _child(workspace, data["project"])
        if archive.suffix != ".owltransfer":
            raise ValueError("private-history job requires .owltransfer")
        if data["operation"] == "export-transfer":
            if not stat.S_ISDIR(project.lstat().st_mode):
                raise ValueError("approved source project missing")
            if archive.exists() or archive.is_symlink():
                check = verify_transfer(archive)
                return {"status": "PAPERCLIP_APPROVED_TRANSFER_ALREADY_PRESENT",
                        "verification": check["status"], "model_calls": 0,
                        "native_agent_migrated": False}
            result = export_transfer(project, archive, data["goal"],
                                     acknowledge_private_history=True)
            return {"status": "PAPERCLIP_APPROVED_VISIBLE_TRANSFER_EXPORTED",
                    "verification": result["status"],
                    "sessions": result["redacted_sessions"], "model_calls": 0,
                    "native_agent_migrated": False}
        verify_transfer(archive)
        if target.exists() or target.is_symlink():
            check = verify_transfer_import(archive, target)
            return {"status": "PAPERCLIP_APPROVED_TRANSFER_IMPORT_ALREADY_PRESENT",
                    "verification": check["status"], "model_calls": 0,
                    "native_agent_migrated": False}
        result = import_transfer(archive, data["target_agent"], target)
        return {"status": "PAPERCLIP_APPROVED_VISIBLE_TRANSFER_IMPORTED",
                "verification": result["status"],
                "sessions": result["session_contexts"], "model_calls": 0,
                "native_agent_migrated": False}
    if (not isinstance(data, dict) or set(data) != {
            "schema", "operation", "project", "archive", "destination",
            "source_agent", "target_agent", "explicit_operator_approval"
    } or data["schema"] != SCHEMA or
            data["explicit_operator_approval"] is not True or
            data["operation"] not in ("export", "import") or
            data["source_agent"] not in AGENTS or
            data["target_agent"] not in TARGETS):
        raise ValueError("job missing explicit operator approval or invalid schema")
    archive = _child(output_root, data["archive"])
    target = _child(output_root, data["destination"])
    project = _child(workspace, data["project"])
    if data["operation"] == "export":
        if not stat.S_ISDIR(project.lstat().st_mode):
            raise ValueError("approved source project unavailable")
        if archive.suffix != ".owlproject":
            raise ValueError("approved export requires .owlproject")
        if archive.exists() or archive.is_symlink():
            # Single-shot: check existing package without redoing work.
            check = verify_export(archive)
            return {"status": "PAPERCLIP_APPROVED_EXPORT_ALREADY_PRESENT",
                    "verification": check["status"], "model_calls": 0,
                    "native_agent_migrated": False}
        result = export_project(project, archive, data["source_agent"])
        return {"status": "PAPERCLIP_APPROVED_STATIC_EXPORT_COMPLETED",
                "verification": result["verification"],
                "files": result["files"], "model_calls": 0,
                "native_agent_migrated": False}
    verify_export(archive)
    if target.exists() or target.is_symlink():
        check = _verify_import(archive, target)
        return {"status": "PAPERCLIP_APPROVED_IMPORT_ALREADY_PRESENT",
                "verification": check["status"], "model_calls": 0,
                "native_agent_migrated": False}
    result = import_project(archive, target, data["target_agent"])
    return {"status": "PAPERCLIP_APPROVED_STATIC_IMPORT_COMPLETED",
            "verification": result["status"],
            "target_agent": result["target_agent"], "model_calls": 0,
            "native_agent_migrated": False}


def process_status():
    """Safe default heartbeat: inspection, no job and no API calls."""
    return {
        "status": "OWL_PAPERCLIP_PROCESS_ADAPTER_READY_READ_ONLY",
        "running_inside_paperclip": bool(os.environ.get("PAPERCLIP_RUN_ID")),
        "allowed_tasks": ["read_only_detect", "operator_approved_static_job",
                          "operator_approved_visible_transfer_job"],
        "implicit_job_execution": False,
        "native_agent_migrated": False,
        "model_calls": 0,
        "runtime_capabilities": detect()["runtimes"],
    }


def make_config(workspace, output_root, python_binary=None):
    workspace = _root(workspace)
    output_root = _root(output_root)
    binary = Path(python_binary or sys.executable).resolve(strict=True)
    if not binary.is_file() or binary.is_symlink():
        raise ValueError("an explicit installed Python interpreter is required")
    return {
        "adapterType": "process",
        "adapterConfig": {
            "command": str(binary),
            "args": ["-m", "workledger.paperclip_integration", "process"],
            "cwd": str(output_root),
            "env": {},
            "timeoutSec": 45,
            "graceSec": 5,
        },
        "runtimeConfig": {"heartbeat": {"enabled": False}},
        "approvalRequiredForActiveJobs": True,
        "config_is_proposal_not_installed": True,
        "workspace": str(workspace),
        "output_root": str(output_root),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="owl-paperclip", description="Local Paperclip bridge for reviewed OWL jobs")
    sub = parser.add_subparsers(dest="action", required=True)
    health = sub.add_parser("doctor")
    health.add_argument("--url", default="http://127.0.0.1:3106")
    sub.add_parser("process", help="Read-only, safe Paperclip heartbeat")
    config = sub.add_parser("config", help="Draft process adapter config; no API mutation")
    config.add_argument("--workspace", required=True)
    config.add_argument("--output-root", required=True)
    config.add_argument("--python")
    job = sub.add_parser("job", help="Run exact owner-approved JSON job in restricted roots")
    job.add_argument("--job-file", required=True)
    job.add_argument("--workspace", required=True)
    job.add_argument("--output-root", required=True)
    args = parser.parse_args(argv)
    if args.action == "doctor":
        result = doctor(args.url)
    elif args.action == "process":
        result = process_status()
    elif args.action == "config":
        result = make_config(args.workspace, args.output_root, args.python)
    else:
        result = approved_job(args.job_file, args.workspace, args.output_root)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
