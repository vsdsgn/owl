"""Standalone offline OWL MVP: source -> verified OWL -> model-ready handoff.

No network, API tokens, native agent resume, model inference or tool replay.
The output includes portable route evidence and a human-readable handoff.
"""
import argparse
import json
import os
import stat
import tempfile
import shutil
from pathlib import Path

from .assets import pack_bundle, unpack_bundle
from .handoff_cli import project_text
from .portable import _decode, canonical, digest
from .route_bundle import pack_route, unpack_route, verify_bundle
from .router import SOURCES, route, verify as verify_route
from .route_loss import ALLOWED
from .vendor_requests import PROVIDERS

SCHEMA = "owl-mvp-offline-1"
FILES = frozenset({"route", "handoff.owlroute", "handoff.txt",
                   "manifest.json", "READY.json"})
MAX_DOC = 12 * 1024 * 1024
SYNTHETIC = {
    "schema": "owl-context-envelope-1",
    "source": "owl-mvp-synthetic-fixture",
    "goal": "Review the proposed synthetic solution and suggest one improvement.",
    "messages": [
        {"role": "user", "content": "Synthetic example: design a simple task list."},
        {"role": "assistant", "content": "Start with add, complete and delete tasks."},
    ],
    "tool_events": [], "attachments": [],
}


def _regular_bytes(path, limit=MAX_DOC):
    p = Path(path)
    if not stat.S_ISREG(p.lstat().st_mode) or p.stat().st_size > limit:
        raise ValueError("unsafe or oversized MVP file")
    with p.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("oversized MVP file")
    return data


def _directory(path):
    p = Path(path)
    if not stat.S_ISDIR(p.lstat().st_mode):
        raise ValueError("unsafe MVP directory or symbolic link")
    return p


def verify_mvp(directory):
    root = _directory(directory)
    if {p.name for p in root.iterdir()} != FILES:
        raise ValueError("unexpected MVP output inventory")
    route_dir = _directory(root / "route")
    verified = verify_route(route_dir)
    archive_path = root / "handoff.owlroute"
    archive = _regular_bytes(archive_path, 32 * 1024 * 1024)
    certified = verify_bundle(archive_path)
    if certified["status"] != "verified":
        raise ValueError("portable route archive is invalid")
    # Compare the portable archive to the exact visible, verified route files.
    with tempfile.TemporaryDirectory(prefix=".owl-mvp-verify-") as tmp:
        unpacked = Path(tmp) / "extracted"
        unpack_route(archive_path, unpacked)
        names = {p.name for p in route_dir.iterdir()}
        if names != {p.name for p in unpacked.iterdir()}:
            raise ValueError("route bundle file inventory changed")
        for name in names:
            if _regular_bytes(route_dir / name) != _regular_bytes(unpacked / name):
                raise ValueError("portable route differs from staged files")
    envelope, assets, _ = unpack_bundle(route_dir / "context.owlpack")
    expected_text = project_text(envelope, assets)
    if _regular_bytes(root / "handoff.txt") != expected_text:
        raise ValueError("human-readable handoff differs from OWL context")
    manifest = _decode(_regular_bytes(root / "manifest.json", 16384))
    route_loss = _decode(_regular_bytes(route_dir / "loss-report.json", 65536))
    expected_manifest = {
        "schema": SCHEMA,
        "source": verified["source"],
        "destination": verified["destination"],
        "messages": len(envelope["messages"]),
        "goal_sha256": digest(envelope["goal"].encode("utf-8")),
        "loss_policy": route_loss["loss_policy"],
        "portable_archive_sha256": digest(archive),
        "native_agent_resumed": False,
        "provider_calls_made": 0,
        "tool_calls_executed": 0,
        "provider_authenticity_verified": False,
        "network_permitted": False,
    }
    if manifest != expected_manifest:
        raise ValueError("MVP manifest semantics mismatch")
    names = {p.name for p in route_dir.iterdir()}
    files = {"route/" + name: _regular_bytes(route_dir / name)
             for name in names}
    for name in ("handoff.owlroute", "handoff.txt", "manifest.json"):
        files[name] = _regular_bytes(root / name, 32 * 1024 * 1024)
    ready = _decode(_regular_bytes(root / "READY.json", 8192))
    if ready != {"schema": SCHEMA,
                 "files": {name: digest(data) for name, data in files.items()},
                 "network_permitted": False}:
        raise ValueError("MVP READY manifest integrity mismatch")
    return {
        "status": "VERIFIED_OFFLINE_MVP",
        "source": verified["source"],
        "destination": verified["destination"],
        "messages": len(envelope["messages"]),
        "portable_archive": "handoff.owlroute",
        "model_request": "route/target.json",
        "human_handoff": "handoff.txt",
        "network_calls": 0,
        "native_session_resumed": False,
        "sender_authenticated": False,
        "loss_acknowledgements": route_loss["loss_policy"]["required_acknowledgements"],
    }


def prepare_mvp(source_adapter, source_path, goal, provider, model, output,
                allow_loss=()):
    if source_adapter not in SOURCES or provider not in PROVIDERS:
        raise ValueError("unsupported source/provider pair")
    target = Path(output).absolute()
    if target.exists() or target.is_symlink():
        raise ValueError("output must be a new directory")
    parent = _directory(target.parent)
    stage = Path(tempfile.mkdtemp(prefix=".owl-mvp-stage-", dir=parent))
    os.chmod(stage, 0o700)
    published = False
    try:
        destination = "request-" + provider
        route_dir = stage / "route"
        route(source_adapter, source_path, goal, destination, route_dir,
              model=model, allow_loss=allow_loss)
        result = verify_route(route_dir)
        envelope, assets, _ = unpack_bundle(route_dir / "context.owlpack")
        handoff = project_text(envelope, assets)
        (stage / "handoff.txt").write_bytes(handoff)
        (stage / "handoff.txt").chmod(0o600)
        bundle = stage / "handoff.owlroute"
        pack_route(route_dir, bundle)
        verify_bundle(bundle)
        route_loss = _decode(_regular_bytes(route_dir / "loss-report.json", 65536))
        manifest = {
            "schema": SCHEMA,
            "source": result["source"],
            "destination": result["destination"],
            "messages": len(envelope["messages"]),
            "goal_sha256": digest(envelope["goal"].encode("utf-8")),
            "loss_policy": route_loss["loss_policy"],
            "portable_archive_sha256": digest(_regular_bytes(bundle, 32*1024*1024)),
            "native_agent_resumed": False,
            "provider_calls_made": 0,
            "tool_calls_executed": 0,
            "provider_authenticity_verified": False,
            "network_permitted": False,
        }
        (stage / "manifest.json").write_bytes(canonical(manifest))
        (stage / "manifest.json").chmod(0o600)
        files = {"route/" + p.name: _regular_bytes(p)
                 for p in route_dir.iterdir()}
        for name in ("handoff.owlroute", "handoff.txt", "manifest.json"):
            files[name] = _regular_bytes(stage / name, 32*1024*1024)
        (stage / "READY.json").write_bytes(canonical({
            "schema": SCHEMA,
            "files": {name: digest(data) for name, data in files.items()},
            "network_permitted": False,
        }))
        (stage / "READY.json").chmod(0o600)
        verify_mvp(stage)
        if target.exists() or target.is_symlink():
            raise FileExistsError("destination appeared before publish")
        os.rename(stage, target)
        published = True
        return verify_mvp(target)
    finally:
        if not published and stage.exists():
            shutil.rmtree(stage)


def demo_mvp(output, provider, model):
    target = Path(output).absolute()
    parent = _directory(target.parent)
    with tempfile.TemporaryDirectory(prefix=".owl-mvp-fixture-", dir=parent) as tmp:
        input_file = Path(tmp) / "synthetic.owlpack"
        pack_bundle(SYNTHETIC, {}, input_file)
        return prepare_mvp("owlpack", input_file, SYNTHETIC["goal"],
                           provider, model, target)


def main():
    parser = argparse.ArgumentParser(
        prog="owl-mvp", description="Local text handoff; zero provider calls")
    cmd = parser.add_subparsers(dest="command", required=True)
    demo = cmd.add_parser("demo", help="Generate and verify a synthetic example")
    demo.add_argument("new_output_directory")
    demo.add_argument("--provider", required=True, choices=sorted(PROVIDERS))
    demo.add_argument("--model", required=True)
    prepare = cmd.add_parser("prepare", help="Import and verify a real local export")
    prepare.add_argument("source_adapter", choices=SOURCES)
    prepare.add_argument("source_file")
    prepare.add_argument("goal")
    prepare.add_argument("new_output_directory")
    prepare.add_argument("--provider", required=True, choices=sorted(PROVIDERS))
    prepare.add_argument("--model", required=True)
    prepare.add_argument("--allow-loss", action="append", choices=ALLOWED,
                         default=[])
    check = cmd.add_parser("verify", help="Revalidate a transferred MVP package")
    check.add_argument("output_directory")
    args = parser.parse_args()
    if args.command == "demo":
        result = demo_mvp(args.new_output_directory, args.provider, args.model)
    elif args.command == "prepare":
        result = prepare_mvp(args.source_adapter, args.source_file,
                             args.goal, args.provider, args.model,
                             args.new_output_directory, args.allow_loss)
    else:
        result = verify_mvp(args.output_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
