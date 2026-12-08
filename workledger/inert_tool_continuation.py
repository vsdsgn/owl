"""Reattach inert original tool evidence after a verified text-only agent turn.

The target never received or executed original tool records. The resulting OWL
archive retains them as historical opaque evidence; this is not tool state
restoration, source filesystem migration or native agent resume.
"""
import argparse
import json
import os
import shutil
import stat
import tempfile
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .portable import canonical, _decode, digest
from .text_handoff import verify_text_handoff

SCHEMA = "owl-inert-tool-evidence-continuation-1"
INVENTORY = frozenset({
    "source.owlpack", "text.owlpack", "continued-text.owlpack",
    "continued-evidence.owlpack", "source-loss-report.json",
    "source-ready.json", "receipt.json", "READY.json",
})
MAX_META = 16384


def _regular(path, limit=MAX_ZIP_BYTES):
    path = Path(path)
    if not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_size > limit:
        raise ValueError("unsafe or oversized evidence file")
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError("oversized evidence file")
    return data


def _directory(path):
    p = Path(path)
    if not stat.S_ISDIR(p.lstat().st_mode):
        raise ValueError("unsafe or symbolic-link evidence directory")
    return p


def _unpack_bytes(raw, parent):
    with tempfile.TemporaryDirectory(prefix=".owl-tool-parse-", dir=parent) as temp:
        filename = Path(temp) / "snapshot.owlpack"
        filename.write_bytes(raw)
        archive, assets, _ = unpack_bundle(filename)
        if assets or archive["attachments"]:
            raise ValueError("binary attachments unsupported in inert evidence path")
        return archive


def _expected(original, text, returned):
    if (original["messages"] != text["messages"] or
            returned["messages"][:len(text["messages"])] != text["messages"]):
        raise ValueError("original text prefix altered during continuation")
    suffix = returned["messages"][len(text["messages"]):]
    if (len(suffix) < 2 or len(suffix) % 2 or
            len(returned["messages"]) > 10000 or
            any(turn["role"] != ("user" if i % 2 == 0 else "assistant")
                for i, turn in enumerate(suffix)) or
            any(not turn["content"].strip() for turn in suffix)):
        raise ValueError("continuation must be completed user/assistant pairs")
    if returned["tool_events"] or returned["attachments"]:
        raise ValueError("target tool executions or attachments unsupported")
    if any("extensions" in m or m["role"] == "tool"
           for m in returned["messages"]):
        raise ValueError("target sent unsupported structured turn")
    if (not original["tool_events"] or
            any(e["status"] == "requested" for e in original["tool_events"])):
        raise ValueError("requires finished source tool evidence")
    if original["attachments"] or text["tool_events"] or text["attachments"]:
        raise ValueError("not an explicitly lossy text handoff")
    # Historical evidence stays byte-for-byte represented in the source
    # archive and semantically identical here. Never replay commands.
    return dict(original, goal=returned["goal"], messages=returned["messages"])


def _report(source, text, continuation, target, sha):
    return {
        "schema": SCHEMA,
        "source_owlpack_sha256": sha["source.owlpack"],
        "text_owlpack_sha256": sha["text.owlpack"],
        "source_loss_report_sha256": sha["source-loss-report.json"],
        "continued_text_sha256": sha["continued-text.owlpack"],
        "continued_evidence_sha256": sha["continued-evidence.owlpack"],
        "source_message_count": len(source["messages"]),
        "continued_message_count": len(continuation["messages"]),
        "original_tool_record_count": len(source["tool_events"]),
        "historical_tool_record_count": len(target["tool_events"]),
        "tool_record_sha256": digest(canonical(source["tool_events"])),
        "source_goal_sha256": digest(source["goal"].encode()),
        "returned_goal_sha256": digest(continuation["goal"].encode()),
        "tool_state_executed": False,
        "tool_execution_effects_transferred": False,
        "native_session_resumed": False,
        "model_inference_performed_by_this_command": False,
        "network_permitted": False,
        "sender_authenticated": False,
    }


def verify(directory):
    root = _directory(directory)
    if {p.name for p in root.iterdir()} != INVENTORY:
        raise ValueError("unexpected evidence continuation inventory")
    blobs = {n: _regular(root / n, MAX_META if n.endswith(".json") else MAX_ZIP_BYTES)
             for n in INVENTORY}
    ready = _decode(blobs["READY.json"])
    if ready != {
        "schema": SCHEMA,
        "files": {n: digest(blob) for n, blob in blobs.items() if n != "READY.json"},
        "network_permitted": False,
    }:
        raise ValueError("continuation READY integrity mismatch")
    # Independently recheck the original explicit-loss projection with
    # its complete READY and loss receipt, not merely message equality.
    with tempfile.TemporaryDirectory(prefix=".owl-tool-source-") as temp:
        source_dir = Path(temp)
        for name, content in (
            ("source.owlpack", blobs["source.owlpack"]),
            ("text.owlpack", blobs["text.owlpack"]),
            ("loss-report.json", blobs["source-loss-report.json"]),
            ("READY.json", blobs["source-ready.json"]),
        ):
            (source_dir / name).write_bytes(content)
        verify_text_handoff(source_dir)
    source = _unpack_bytes(blobs["source.owlpack"], root)
    text = _unpack_bytes(blobs["text.owlpack"], root)
    returned = _unpack_bytes(blobs["continued-text.owlpack"], root)
    evidence = _unpack_bytes(blobs["continued-evidence.owlpack"], root)
    expected = _expected(source, text, returned)
    if evidence != expected:
        raise ValueError("historical tool evidence changed after continuation")
    sha = {name: digest(data) for name, data in blobs.items()
           if name.endswith(".owlpack") or name == "source-loss-report.json"}
    report = _decode(blobs["receipt.json"])
    if report != _report(source, text, returned, evidence, sha):
        raise ValueError("historical tool receipt mismatch")
    return {
        "status": "VERIFIED_INERT_TOOL_EVIDENCE_CONTINUATION",
        "preserved_messages": len(source["messages"]),
        "returned_messages": len(returned["messages"]),
        "historical_tool_records": len(evidence["tool_events"]),
        "tools_executed": 0,
        "native_session_resumed": False,
        "network_calls": 0,
    }


def reattach(verified_handoff_directory, new_continued_owlpack,
             new_output_directory, *, acknowledge_inert_tools=False):
    if acknowledge_inert_tools is not True:
        raise ValueError("explicit acknowledgement of inert historical tools required")
    original_dir = _directory(verified_handoff_directory)
    if verify_text_handoff(original_dir)["status"] != "verified":
        raise ValueError("original source and loss receipt not verified")
    target = Path(new_output_directory).absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError("output must be a new directory")
    parent = _directory(target.parent)
    blobs = {
        "source.owlpack": _regular(original_dir / "source.owlpack"),
        "text.owlpack": _regular(original_dir / "text.owlpack"),
        "continued-text.owlpack": _regular(new_continued_owlpack),
        "source-loss-report.json": _regular(original_dir / "loss-report.json", MAX_META),
        "source-ready.json": _regular(original_dir / "READY.json", MAX_META),
    }
    original = _unpack_bytes(blobs["source.owlpack"], parent)
    text = _unpack_bytes(blobs["text.owlpack"], parent)
    continued = _unpack_bytes(blobs["continued-text.owlpack"], parent)
    expected = _expected(original, text, continued)
    stage = Path(tempfile.mkdtemp(prefix=".owl-inert-tool-", dir=parent))
    os.chmod(stage, 0o700)
    committed = False
    try:
        for name, data in blobs.items():
            p = stage / name
            p.write_bytes(data)
            p.chmod(0o600)
        archive = stage / "continued-evidence.owlpack"
        pack_bundle(expected, {}, archive)
        archive.chmod(0o600)
        sha = {name: digest((stage / name).read_bytes())
               for name in ("source.owlpack", "text.owlpack", "continued-text.owlpack",
                            "continued-evidence.owlpack", "source-loss-report.json",
                            "source-ready.json")}
        receipt = stage / "receipt.json"
        receipt.write_bytes(canonical(_report(original, text, continued, expected, sha)))
        receipt.chmod(0o600)
        ready = stage / "READY.json"
        ready.write_bytes(canonical({
            "schema": SCHEMA,
            "files": {name: digest((stage / name).read_bytes())
                      for name in (*sha.keys(), "receipt.json")},
            "network_permitted": False,
        }))
        ready.chmod(0o600)
        verify(stage)
        if target.exists() or target.is_symlink():
            raise FileExistsError("output appeared during publication")
        os.rename(stage, target)
        committed = True
        return verify(target)
    finally:
        if not committed and stage.exists():
            shutil.rmtree(stage)


def main():
    cli = argparse.ArgumentParser(prog="owl-inert-tools")
    sub = cli.add_subparsers(dest="cmd", required=True)
    prepare = sub.add_parser("reattach")
    prepare.add_argument("verified_text_handoff_directory")
    prepare.add_argument("continued_text_owlpack")
    prepare.add_argument("new_output_directory")
    prepare.add_argument("--acknowledge-inert-tools", action="store_true")
    check = sub.add_parser("verify")
    check.add_argument("evidence_continuation_directory")
    args = cli.parse_args()
    if args.cmd == "reattach":
        result = reattach(
            args.verified_text_handoff_directory, args.continued_text_owlpack,
            args.new_output_directory,
            acknowledge_inert_tools=args.acknowledge_inert_tools)
    else:
        result = verify(args.evidence_continuation_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
