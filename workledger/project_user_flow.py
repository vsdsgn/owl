"""Privacy-first user workflow for an explicitly selected OWL project.

Preview -> opt-in prepare -> verify -> opt-in accept/next. These are inert
local file operations, NOT live provider/agent invocations or session migration.
"""
import argparse
import json
import os
import stat
import tempfile
from pathlib import Path

from .portable import digest, _decode
from .project_source_bridge import _root, _read

from .project_source_bridge import (
    EXPECTED_FILES, _text_files, prepare_route, verify_route,
)
from .project_flow import ADVANCED_FILES, advance_flow, verify_flow
from .vendor_requests import PROVIDERS

SCHEMA = "owl-project-user-workflow-1"
MAX_PATHS_BYTES = 65536


def read_paths(path):
    item = Path(path)
    st = item.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > MAX_PATHS_BYTES:
        raise ValueError("paths file must be a bounded regular file")
    raw = _read(item, MAX_PATHS_BYTES)
    if len(raw) > MAX_PATHS_BYTES:
        raise ValueError("oversized paths file")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise ValueError("paths file must be UTF-8") from exc
    if not lines or any(not line or line.strip() != line for line in lines):
        raise ValueError("one exact relative path per line; no blank/trimmed paths")
    return lines


def _risk_preview():
    return {
        "data_transmission": "selected file contents embedded as plaintext in request",
        "selected_files_only": True,
        "unselected_files_omitted": True,
        "binary_files_unsupported": True,
        "native_session_and_account": "not migrated",
        "secrets_credentials_and_tokens": "must not be included",
        "skills_and_automations": "static descriptors only; never executed",
        "provider_reply": "not yet received or authenticated",
        "provider_calls": 0,
        "loss_preview_status": "PARTIAL_STATIC_PROJECT_ONLY",
    }


def plan_project(source_dir, paths, source_file, goal, provider, model):
    """Run the real preparation/validation in a disposable private folder.

    Returned JSON is metadata only; never echo selected contents or goal.
    """
    if provider not in PROVIDERS:
        raise ValueError("unknown provider")
    with tempfile.TemporaryDirectory(prefix="owl-project-plan-") as temp:
        package = Path(temp) / "prepared"
        verified = prepare_route(
            source_dir, paths, source_file, goal, provider, model, package)
        _, files = _text_files(package / "project.zip")
        caps = _decode(_read(package / "receipt.json", 65536))["capabilities"]
        return {
            "schema": SCHEMA,
            "status": "PROJECT_PREVIEW_VERIFIED",
            "source_file": source_file,
            "goal_sha256": digest(goal.encode("utf-8")),
            "source_sha256": verified["source_sha256"],
            "destination_provider": provider,
            "destination_model": model,
            "file_count": len(files),
            "total_text_bytes": sum(len(item["text"].encode("utf-8")) for item in files),
            "selected_file_sha256": {item["path"]: item["sha256"] for item in files},
            "static_capabilities": caps,
            "risk_preview": _risk_preview(),
            "required_confirmations": [
                "acknowledge_plaintext",
                "acknowledge_provider_disclosure",
            ],
            "provider_calls": 0,
            "network_permitted": False,
        }


def _check_preview(preview):
    """Confirm preview shape and digest; this is NOT an origin signature."""
    if not isinstance(preview, dict) or preview.get("schema") != SCHEMA:
        raise ValueError("reviewed preview must be an OWL project preview")
    if preview.get("status") != "PROJECT_PREVIEW_VERIFIED":
        raise ValueError("preview is not ready for review")
    return preview


def prepare_project(source_dir, paths, source_file, goal, provider, model,
                    output, *, reviewed_preview=None,
                    acknowledge_plaintext=False,
                    acknowledge_provider_disclosure=False):
    """Publish only the *exact same* selected snapshot the human reviewed.

    The private candidate package is compared with the reviewed preview
    immediately before publication. Changed selected files or goal fail closed.
    """
    if (acknowledge_plaintext is not True or
            acknowledge_provider_disclosure is not True):
        raise ValueError("explicit plaintext and provider disclosure acknowledgements required")
    preview = _check_preview(reviewed_preview)
    if (preview.get("source_file") != source_file or
            preview.get("goal_sha256") != digest(goal.encode("utf-8")) or
            preview.get("destination_provider") != provider or
            preview.get("destination_model") != model):
        raise ValueError("project goal/provider/source changed since preview")

    destination = Path(output).absolute()
    parent = _root(destination.parent)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("output destination already exists")

    with tempfile.TemporaryDirectory(prefix=".owl-user-review-", dir=parent) as temp:
        candidate = Path(temp) / "package"
        prepare_route(source_dir, paths, source_file, goal, provider, model,
                      candidate)
        verified = verify_route(candidate)
        _, files = _text_files(candidate / "project.zip")
        caps = _decode(_read(candidate / "receipt.json", 65536))["capabilities"]
        expected = {
            "schema": SCHEMA,
            "status": "PROJECT_PREVIEW_VERIFIED",
            "source_file": source_file,
            "goal_sha256": digest(goal.encode("utf-8")),
            "source_sha256": verified["source_sha256"],
            "destination_provider": provider,
            "destination_model": model,
            "file_count": len(files),
            "total_text_bytes": sum(len(item["text"].encode("utf-8")) for item in files),
            "selected_file_sha256": {item["path"]: item["sha256"] for item in files},
            "static_capabilities": caps,
            "risk_preview": preview.get("risk_preview"),
            "required_confirmations": preview.get("required_confirmations"),
            "provider_calls": 0,
            "network_permitted": False,
        }
        # Compare ALL files, not only the source artifact; verify fixed risk
        # declarations rather than trusting arbitrary preview metadata.
        if expected != preview:
            raise ValueError("selected project or review preview changed; re-preview required")
        if (preview["risk_preview"] != _risk_preview() or
                preview["required_confirmations"] !=
                ["acknowledge_plaintext", "acknowledge_provider_disclosure"]):
            raise ValueError("preview disclosure metadata was altered")
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("output destination appeared during preparation")
        os.rename(candidate, destination)
    checked = verify_route(destination)
    return {
        "schema": SCHEMA,
        "status": "PROJECT_REQUEST_READY_OFFLINE",
        "destination_provider": provider,
        "source_sha256": checked["source_sha256"],
        "file_count": checked["file_count"],
        "preview_source_unchanged": True,
        "reviewed_all_selected_files_unchanged": True,
        "output": str(destination),
        "request_path": "provider-request/request.json",
        "portable_project_archive": "project.zip",
        "provider_calls": 0,
        "native_agent_migrated": False,
        "provider_disclosure_acknowledged": True,
    }


def inspect_package(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("missing ordinary project directory")
    inventory = {part.name for part in root.iterdir()}
    if inventory == EXPECTED_FILES:
        result = verify_route(root)
        kind = "source-request"
    elif inventory == ADVANCED_FILES:
        result = verify_flow(root)
        kind = "continued-project"
    else:
        raise ValueError("unsupported project package inventory")
    return {
        "schema": SCHEMA,
        "status": "PROJECT_PACKAGE_VERIFIED",
        "kind": kind,
        "verification": result,
        "source_file_contents_printed": False,
        "native_agent_migrated": False,
    }


def next_project(previous, supplied_response, output, provider, model,
                 *, acknowledge_unverified_response=False,
                 allow_reasoning_loss=False):
    if acknowledge_unverified_response is not True:
        raise ValueError("explicit unverified provider response acknowledgement required")
    # All original input bytes and reply are verified by the strict nested
    # OWL bridge, but untrusted supplied reply MUST NOT be labeled authentic.
    state = advance_flow(previous, supplied_response, output, provider, model,
                         allow_reasoning_loss=allow_reasoning_loss)
    return {
        "schema": SCHEMA,
        "status": "PROJECT_NEXT_REQUEST_READY_OFFLINE",
        "completed_hops": state["completed_hops"],
        "next_provider": state["next_provider"],
        "original_source_capsule_sha256": state["source_capsule_sha256"],
        "output": str(Path(output).absolute()),
        "provider_calls": 0,
        "model_response_origin_authenticated": False,
        "native_agent_migrated": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="owl-project-user",
        description="Explicit offline project preview, consent and handoff")
    actions = parser.add_subparsers(dest="action", required=True)
    for kind in ("preview", "prepare"):
        p = actions.add_parser(kind)
        p.add_argument("source_root")
        if kind == "prepare":
            p.add_argument("new_output_directory")
            p.add_argument("--reviewed-preview", required=True,
                           help="Previously reviewed JSON preview file")
            p.add_argument("--acknowledge-plaintext", action="store_true")
            p.add_argument("--acknowledge-provider-disclosure", action="store_true")
        p.add_argument("--paths-file", required=True)
        p.add_argument("--source-file", required=True)
        p.add_argument("--goal", required=True)
        p.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
        p.add_argument("--model", required=True)
    inspect = actions.add_parser("verify")
    inspect.add_argument("project_directory")
    hop = actions.add_parser("next")
    hop.add_argument("previous_project_directory")
    hop.add_argument("supplied_response_json")
    hop.add_argument("new_output_directory")
    hop.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
    hop.add_argument("--model", required=True)
    hop.add_argument("--acknowledge-unverified-response", action="store_true")
    hop.add_argument("--allow-reasoning-loss", action="store_true")
    args = parser.parse_args(argv)
    if args.action in ("preview", "prepare"):
        paths = read_paths(args.paths_file)
        values = (args.source_root, paths, args.source_file, args.goal,
                  args.provider, args.model)
        if args.action == "preview":
            result = plan_project(*values)
        else:
            preview = _decode(_read(args.reviewed_preview, MAX_PATHS_BYTES))
            result = prepare_project(
                *values, args.new_output_directory, reviewed_preview=preview,
                acknowledge_plaintext=args.acknowledge_plaintext,
                acknowledge_provider_disclosure=args.acknowledge_provider_disclosure)
    elif args.action == "verify":
        result = inspect_package(args.project_directory)
    else:
        result = next_project(
            args.previous_project_directory, args.supplied_response_json,
            args.new_output_directory, args.provider, args.model,
            acknowledge_unverified_response=args.acknowledge_unverified_response,
            allow_reasoning_loss=args.allow_reasoning_loss)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
