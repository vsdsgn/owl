"""Public OWL command-line interface: safe offline interoperability by default.

This is a local converter, not a chat client, credential manager, or native
agent-session migrator. Provider execution is opt-in through continuation/live commands.
"""
import argparse
import json
import platform
import sys
import tempfile
from pathlib import Path
from importlib import metadata

from .mvp_cli import demo_mvp, prepare_mvp, verify_mvp
from .route_loss import ALLOWED
from .router import SOURCES
from .vendor_requests import PROVIDERS

DIST_NAME = "open-work-ledger-bootstrap"
DEV_VERSION = "0.2.0rc1"
SCHEMA = "owl-public-cli-1"


def _version():
    for name in (DIST_NAME, "open-work-ledger-core"):
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    return DEV_VERSION


def formats():
    return {
        "schema": SCHEMA,
        "status": "SUPPORTED_RESTRICTED_TEXT_FORMATS",
        "sources": sorted(SOURCES),
        "destinations": sorted(PROVIDERS),
        "policy": {
            "text_only": True,
            "loss_default": "reject",
            "explicit_loss_categories": list(ALLOWED),
            "native_agent_session_resume": False,
            "consumer_account_migration": False,
            "tools_executed": False,
            "paid_provider_calls": False,
            "external_network": False,
            "optional_explicit_openrouter_live": True,
            "optional_reviewed_openrouter_function_patch": True,
            "automatic_patch_application": False,
            "live_models": [
                "google/gemini-3.1-flash-lite", "openai/gpt-4.1-mini",
            ],
        },
    }


def doctor():
    # An independent round-trip on the installed package, not just import().
    # Temporary sample contains synthetic content only.
    outputs = []
    with tempfile.TemporaryDirectory(prefix="owl-doctor-") as tmp:
        for provider, model in (
            ("openai", "gpt-4.1-mini"),
            ("openrouter", "google/gemini-3.1-flash-lite"),
            ("anthropic", "claude-sonnet-4-5"),
            ("gemini", "gemini-2.5-flash"),
        ):
            target = Path(tmp) / provider
            created = demo_mvp(target, provider, model)
            checked = verify_mvp(target)
            if created != checked or checked["status"] != "VERIFIED_OFFLINE_MVP":
                raise RuntimeError("OWL offline roundtrip did not verify")
            outputs.append(provider)
    return {
        "schema": SCHEMA,
        "status": "READY_OFFLINE_TEXT_MVP",
        "version": _version(),
        "python": platform.python_version(),
        "destinations_tested": outputs,
        "network_calls": 0,
        "api_key_required": False,
        "native_agent_session_resume": False,
    }


def inspect(destination):
    checked = verify_mvp(destination)
    root = Path(destination)
    return {
        "schema": SCHEMA,
        "status": "VERIFIED_PACKAGE_INSPECTED",
        "verification": checked,
        "artifacts": [
            {"path": name, "bytes": (root / name).stat().st_size}
            for name in ("handoff.owlroute", "handoff.txt",
                         "route/target.json", "route/loss-report.json")
        ],
        "message_text_returned": False,
        "secrets_returned": False,
    }


def main(argv=None):
    requested = list(sys.argv[1:] if argv is None else argv)
    if not requested:
        from .quickstart import wizard, continuation_exit_code
        if not sys.stdin.isatty():
            print("Run 'owl' in an interactive terminal, or use 'owl --help'.")
            return 0
        return continuation_exit_code(wizard())
    if requested[0] == "global":
        from .user_capabilities import main as global_main
        try:
            global_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested[0] == 'projects':
        from .project_discovery import main as projects_main
        try:
            return projects_main(requested[1:])
        except (ValueError, OSError, RuntimeError) as exc:
            print('owl: ' + str(exc), file=sys.stderr)
            return 2
    if requested[0] == "inspect" and "--project" in requested[1:]:
        from .capability_inventory import main as inspect_main
        try:
            inspect_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested[0] == 'resources':
        from .resource_inventory import main as resources_main
        try:
            return resources_main(requested[1:])
        except (ValueError, OSError, RuntimeError) as exc:
            print('owl: ' + str(exc), file=sys.stderr)
            return 2
    if requested[0] == "continue":
        from .native_continuation import main as continuation_main
        try:
            return continuation_main(requested[1:]) or 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested[0] == "connect":
        from .connect_manager import main as connect_main
        if len(requested) == 1:
            if not sys.stdin.isatty():
                print("Use 'owl connect add chatgpt-web --export /path/export.zip'.",
                      file=sys.stderr)
                return 2
            from .quickstart import connect_prompt
            connect_prompt()
            return 0
        try:
            return connect_main(requested[1:])
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested[0] == "status":
        from .connect_manager import status, print_status
        if requested[1:] == ["--json"]:
            print(json.dumps(status(), sort_keys=True))
        elif not requested[1:]:
            print_status(sys.stdout)
        else:
            print("owl status: only --json is supported", file=sys.stderr)
            return 2
        return 0
    if requested[0] == "migrate":
        from .quickstart import main as migration_main
        try:
            return migration_main(requested[1:])
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] in ("backup", "restore", "verify-backup"):
        from .secure_backup import main as secure_main
        try:
            secure_main(requested)
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] == "cloud-review":
        from .cloud_review import main as review_main
        try:
            review_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] == "cloud":
        from .cloud_exports import main as cloud_main
        try:
            cloud_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] == "library":
        from .library_migration import main as library_main
        try:
            library_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] == "distribute":
        from .multi_recipient import main as distribute_main
        try:
            distribute_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] == "transfer":
        from .unified_transfer import main as transfer_main
        try:
            transfer_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] == "export" and "--with-history" in requested:
        from .unified_transfer import main as transfer_main
        try:
            transfer_main(["export"] + [x for x in requested[1:]
                                       if x != "--with-history"])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if (requested and requested[0] == "import" and len(requested) > 1 and
            requested[1].endswith(".owltransfer")):
        from .unified_transfer import main as transfer_main
        try:
            transfer_main(["import"] + requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] == "sessions":
        from .native_session_auto import main as native_main
        try:
            native_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] == "paperclip":
        from .paperclip_integration import main as paperclip_main
        try:
            paperclip_main(requested[1:])
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    if requested and requested[0] in ("detect", "scan", "export", "import", "verify-import"):
        from .auto_cli import main as auto_main
        try:
            auto_main(requested)
            return 0
        except (ValueError, OSError, RuntimeError) as exc:
            print("owl: " + str(exc), file=sys.stderr)
            return 2
    parser = argparse.ArgumentParser(
        prog="owl", description="Portable offline LLM context handoff")
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("version", help="Show installed release version")
    subs.add_parser("formats", help="List explicitly supported input/output formats")
    subs.add_parser('projects', help='Find projects referenced by supported local client stores')
    subs.add_parser('migrate', help='Free guided project transfer: owl migrate --offline')
    subs.add_parser('resources', help='Inventory/save available export and local resource files offline')
    health = subs.add_parser("doctor", help="Test the install or inspect native continuation setup")
    health.add_argument('--setup', action='store_true', help='Check local setup without running clients or reading credentials')
    health.add_argument('--to', choices=('claude', 'codex', 'gemini', 'opencode', 'hermes'),
                        help='With --setup, check one receiving client; missing setup returns exit 2')
    health.add_argument('--json', action='store_true', help='Return setup diagnostics as JSON')
    for command in ("detect", "scan", "export", "import", "verify-import", "continue", "global", "paperclip", "sessions", "transfer", "distribute", "library", "cloud", "cloud-review", "backup", "restore", "verify-backup"):
        subs.add_parser(command, help="Automatic local project handoff / Paperclip bridge")
    demo = subs.add_parser("demo", help="Create a synthetic portable context package")
    demo.add_argument("output", help="New local directory (never overwritten)")
    demo.add_argument("--to", required=True, choices=sorted(PROVIDERS))
    demo.add_argument("--model", required=True)
    convert = subs.add_parser("convert", help="Convert a selected local export to OWL")
    convert.add_argument("--from", dest="source_kind", required=True, choices=SOURCES)
    convert.add_argument("--input", required=True, help="Existing local input file")
    convert.add_argument("--goal", required=True, help="Exact desired next task")
    convert.add_argument("--to", required=True, choices=sorted(PROVIDERS))
    convert.add_argument("--model", required=True)
    convert.add_argument("--output", required=True, help="New private directory")
    convert.add_argument("--allow-loss", action="append", choices=ALLOWED,
                         default=[], help="Acknowledge one explicit metadata-loss class")
    verify = subs.add_parser("verify", help="Independently check a portable package")
    verify.add_argument("directory")
    inspect_cmd = subs.add_parser("inspect", help="Check metadata without reading dialogue")
    inspect_cmd.add_argument("directory")
    live = subs.add_parser("live", help="One explicitly authorized OpenRouter model turn")
    live.add_argument("verified_package", help="Existing OWL OpenRouter handoff")
    live.add_argument("--output", required=True, help="New private evidence directory")
    live.add_argument("--confirm-paid", action="store_true")
    live.add_argument("--acknowledge-context", action="store_true")
    live.add_argument("--acknowledge-reasoning-loss", action="store_true")
    live.add_argument("--max-key-cap-usd", type=float, default=1.0)
    check_live = subs.add_parser("verify-live", help="Verify saved provider evidence offline")
    check_live.add_argument("directory")
    next_goal = subs.add_parser("retask", help="Safely set a new goal after a completed text turn")
    next_goal.add_argument("completed_owlpack", help="Verified finished text history")
    next_goal.add_argument("--goal", required=True, help="New explicit objective")
    next_goal.add_argument("--output", required=True, help="New output OWL archive")
    args = parser.parse_args(requested)

    try:
        if args.command == "version":
            result = {"schema": SCHEMA, "version": _version()}
        elif args.command == "formats":
            result = formats()
        elif args.command == "doctor":
            if args.to and not args.setup:
                parser.error('--to requires --setup')
            if args.setup:
                from .setup_diagnostics import check_setup, print_setup
                result = check_setup([args.to] if args.to else None)
                if args.json:
                    print(json.dumps(result, sort_keys=True))
                else:
                    print_setup(result, sys.stdout)
                return 2 if result['status'] == 'SETUP_REQUIRED' else 0
            result = doctor()
        elif args.command == "demo":
            result = demo_mvp(args.output, args.to, args.model)
        elif args.command == "convert":
            result = prepare_mvp(
                args.source_kind, args.input, args.goal, args.to, args.model,
                args.output, allow_loss=args.allow_loss)
        elif args.command == "verify":
            if Path(args.directory).suffix == ".owltransfer":
                from .unified_transfer import verify_transfer
                result = verify_transfer(args.directory)
            elif Path(args.directory).suffix == ".owlproject":
                from .auto_cli import verify_export
                result = verify_export(args.directory)
            else:
                result = verify_mvp(args.directory)
        elif args.command == "live":
            from os import environ
            from .public_live import run_one
            result = run_one(
                args.verified_package, args.output,
                environ.get("OPENROUTER_API_KEY", ""),
                confirm_paid=args.confirm_paid,
                acknowledge_context=args.acknowledge_context,
                acknowledge_reasoning_loss=args.acknowledge_reasoning_loss,
                max_key_cap_usd=args.max_key_cap_usd,
            )
        elif args.command == "verify-live":
            from .public_live import verify_saved
            result = verify_saved(args.directory)
        elif args.command == "retask":
            from .retask import retask
            result = retask(args.completed_owlpack, args.goal, args.output)
        else:
            result = inspect(args.directory)
    except (ValueError, OSError, RuntimeError) as exc:
        print("owl: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
