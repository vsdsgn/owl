"""Verify a redacted or real-Claude text OpenRouter answer for a next agent.

All operations are offline. Copies the *complete* first-hop evidence so the
second-hop request can be independently verified without the source machine.
No provider contact, credential handling, native resume, or tool execution.
"""
import os
import shutil
import stat
import tempfile
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .openrouter_task_one_shot import verify_saved_result
from .openrouter_real_claude_one_shot import verify_saved as verify_real_claude
from .portable import _decode, canonical, digest
from .vendor_requests import PROVIDERS, build_request

SCHEMA = "owl-next-agent-handoff-1"
EVIDENCE_FILES = frozenset({
    "attempt.json", "provider-shape.json", "source.owlpack",
    "returned.owlpack", "receipt.json",
})
FILES = frozenset({"first-hop", "next-source.owlpack", "request.json",
                   "receipt.json", "READY.json"})
MAX_REQUEST = 128 * 1024
MAX_RECEIPT = 8192
MAX_GOAL_CHARS = 4000


def _regular(path, limit):
    path = Path(path)
    mode = path.lstat().st_mode
    if not stat.S_ISREG(mode) or path.stat().st_size > limit:
        raise ValueError("unsafe or oversized OWL handoff file")
    with path.open("rb") as stream:
        result = stream.read(limit + 1)
    if len(result) > limit:
        raise ValueError("oversized OWL handoff file")
    return result


def _directory(path):
    path = Path(path)
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise ValueError("non-directory or symbolic-link OWL handoff")
    return path


def _read_owl(data, parent):
    # Parse only the bytes that were already bounded; never reopen an
    # untrusted source path after the receipt digest has been checked.
    with tempfile.TemporaryDirectory(prefix=".owl-next-verify-", dir=parent) as temp:
        archive = Path(temp) / "context.owlpack"
        archive.write_bytes(data)
        envelope, assets, _ = unpack_bundle(archive)
        return envelope, assets


def _first_hop_verified(directory):
    directory = _directory(directory)
    receipt = _decode(_regular(directory / "receipt.json", MAX_RECEIPT))
    if not isinstance(receipt, dict):
        raise ValueError("invalid first-hop receipt")
    kind = receipt.get("schema")
    if kind == "owl-openrouter-redacted-task-one-shot-1":
        result = verify_saved_result(directory)
        if result.get("status") != "OFFLINE_EVIDENCE_VERIFIED":
            raise ValueError("unverified redacted provider response")
    elif kind == "owl-real-claude-openrouter-one-shot-1":
        result = verify_real_claude(directory)
        if result.get("status") != "VERIFIED_OFFLINE_PROVIDER_EVIDENCE":
            raise ValueError("unverified Claude provider response")
    else:
        raise ValueError("unsupported first-hop proof type")
    return kind, result


def _expected(root):
    root = _directory(root)
    if {p.name for p in root.iterdir()} != FILES:
        raise ValueError("unexpected next-hop file inventory")
    evidence_dir = _directory(root / "first-hop")
    if {p.name for p in evidence_dir.iterdir()} != EVIDENCE_FILES:
        raise ValueError("unexpected first-hop file inventory")
    kind, result = _first_hop_verified(evidence_dir)
    count = result.get("messages", result.get("returned_messages"))
    if count not in (4, 16):
        raise ValueError("first hop has unsupported visible message count")
    evidence_bytes = {}
    for name in sorted(EVIDENCE_FILES):
        maximum = MAX_ZIP_BYTES if name.endswith(".owlpack") else MAX_RECEIPT
        evidence_bytes[name] = _regular(evidence_dir / name, maximum)
    original, assets = _read_owl(evidence_bytes["returned.owlpack"], root)
    if assets or original["tool_events"] or original["attachments"]:
        raise ValueError("first hop contains unsupported tool data")
    if original["messages"][-1]["role"] != "assistant":
        raise ValueError("first hop did not finish with an assistant")
    receipt = _decode(_regular(root / "receipt.json", MAX_RECEIPT))
    if not isinstance(receipt, dict) or set(receipt) != {
        "schema", "provider", "model", "goal", "first_hop_sha256",
        "first_hop_kind", "first_hop_verification_status",
        "next_source_sha256", "request_sha256", "source_messages",
        "next_request_messages", "network_calls", "tool_execution",
        "native_session_resumed", "provider_authenticity_verified",
    }:
        raise ValueError("unsupported next-hop receipt")
    if receipt["schema"] != SCHEMA or receipt["provider"] not in PROVIDERS:
        raise ValueError("unsupported next-hop provider")
    goal = receipt["goal"]
    if not isinstance(goal, str) or not goal.strip() or len(goal) > MAX_GOAL_CHARS:
        raise ValueError("invalid next-hop goal")
    if any(receipt.get(x) is not False for x in (
        "tool_execution", "native_session_resumed", "provider_authenticity_verified"
    )) or receipt["network_calls"] != 0:
        raise ValueError("unsupported execution or authenticity claim")
    next_source = dict(original, goal=goal)
    archive_bytes = _regular(root / "next-source.owlpack", MAX_ZIP_BYTES)
    next_read, next_assets = _read_owl(archive_bytes, root)
    if next_assets or next_read != next_source:
        raise ValueError("next-hop source did not preserve first-hop answer")
    request = build_request(next_source, receipt["provider"], receipt["model"],
                            max_output_tokens=384)
    request_body = canonical(request["body"])
    actual_request = _regular(root / "request.json", MAX_REQUEST)
    if actual_request != request_body:
        raise ValueError("next-hop request differs from verified OWL history")
    expected = {
        "schema": SCHEMA,
        "provider": receipt["provider"], "model": receipt["model"],
        "goal": goal,
        "first_hop_kind": kind,
        "first_hop_verification_status": result["status"],
        "first_hop_sha256": digest(evidence_bytes["returned.owlpack"]),
        "next_source_sha256": digest(archive_bytes),
        "request_sha256": digest(request_body),
        "source_messages": len(original["messages"]),
        "next_request_messages": len(request["body"].get("messages",
                                                       request["body"].get("contents", []))),
        "network_calls": 0,
        "tool_execution": False,
        "native_session_resumed": False,
        "provider_authenticity_verified": False,
    }
    if receipt != expected:
        raise ValueError("next-hop receipt does not match evidence")
    all_digests = {name: digest(value) for name, value in evidence_bytes.items()}
    ready = _decode(_regular(root / "READY.json", MAX_RECEIPT))
    if ready != {
        "schema": SCHEMA,
        "files": {
            "first-hop/" + name: sha for name, sha in all_digests.items()
        } | {name: digest(_regular(root / name, MAX_ZIP_BYTES
                                   if name == "next-source.owlpack" else MAX_REQUEST
                                   if name == "request.json" else MAX_RECEIPT))
             for name in ("next-source.owlpack", "request.json", "receipt.json")},
        "network_permitted": False,
    }:
        raise ValueError("next-hop READY integrity check failed")
    return {
        "status": "VERIFIED_SECOND_AGENT_REQUEST_OFFLINE",
        "provider": receipt["provider"], "model": receipt["model"],
        "preserved_messages": len(original["messages"]),
        "request_messages": expected["next_request_messages"],
        "network_calls": 0,
        "native_session_resumed": False,
        "provider_authenticity_verified": False,
    }


def verify_next_agent(directory):
    return _expected(directory)


def prepare_next_agent(source_evidence, output_directory, provider, model, goal,
                       *, acknowledge_plaintext=False):
    if acknowledge_plaintext is not True:
        raise ValueError("explicit plaintext export acknowledgement required")
    if provider not in PROVIDERS or not isinstance(model, str):
        raise ValueError("invalid second-agent provider or model")
    if not isinstance(goal, str) or not goal.strip() or len(goal) > MAX_GOAL_CHARS:
        raise ValueError("invalid second-agent goal")
    source = _directory(source_evidence)
    if {p.name for p in source.iterdir()} != EVIDENCE_FILES:
        raise ValueError("unexpected first-hop inventory")
    first_kind, source_result = _first_hop_verified(source)
    destination = Path(output_directory)
    if not destination.is_absolute() or destination.exists() or destination.is_symlink():
        raise ValueError("destination must be a new absolute path")
    parent = _directory(destination.parent)
    stage = Path(tempfile.mkdtemp(prefix=".owl-second-hop-", dir=parent))
    os.chmod(stage, 0o700)
    published = False
    try:
        dst = stage / "first-hop"
        dst.mkdir(mode=0o700)
        evidence = {}
        for name in sorted(EVIDENCE_FILES):
            maximum = MAX_ZIP_BYTES if name.endswith(".owlpack") else MAX_RECEIPT
            data = _regular(source / name, maximum)
            evidence[name] = data
            path = dst / name
            path.write_bytes(data)
            path.chmod(0o600)
        copied_kind, copied_result = _first_hop_verified(dst)
        if copied_kind != first_kind or copied_result != source_result:
            raise ValueError("first-hop copy changed during staging")
        original, assets = _read_owl(evidence["returned.owlpack"], stage)
        if assets or original["tool_events"] or original["attachments"]:
            raise ValueError("tool execution cannot be moved through text route")
        new_source = dict(original, goal=goal)
        new_archive = stage / "next-source.owlpack"
        pack_bundle(new_source, {}, new_archive)
        request = build_request(new_source, provider, model, max_output_tokens=384)
        req_bytes = canonical(request["body"])
        if len(req_bytes) > MAX_REQUEST:
            raise ValueError("second agent input exceeds request cap")
        (stage / "request.json").write_bytes(req_bytes)
        receipt = {
            "schema": SCHEMA, "provider": provider, "model": model, "goal": goal,
            "first_hop_kind": first_kind,
            "first_hop_verification_status": source_result["status"],
            "first_hop_sha256": digest(evidence["returned.owlpack"]),
            "next_source_sha256": digest(new_archive.read_bytes()),
            "request_sha256": digest(req_bytes),
            "source_messages": len(original["messages"]),
            "next_request_messages": len(request["body"].get(
                "messages", request["body"].get("contents", []))),
            "network_calls": 0, "tool_execution": False,
            "native_session_resumed": False,
            "provider_authenticity_verified": False,
        }
        (stage / "receipt.json").write_bytes(canonical(receipt))
        file_digests = {
            "first-hop/" + name: digest(data) for name, data in evidence.items()
        }
        for name in ("next-source.owlpack", "request.json", "receipt.json"):
            file_digests[name] = digest((stage / name).read_bytes())
        (stage / "READY.json").write_bytes(canonical({
            "schema": SCHEMA, "files": file_digests,
            "network_permitted": False,
        }))
        for p in stage.iterdir():
            if p.is_file():
                p.chmod(0o600)
        _expected(stage)
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("destination appeared during staging")
        os.rename(stage, destination)
        published = True
        return verify_next_agent(destination)
    finally:
        if not published and stage.exists():
            shutil.rmtree(stage)
