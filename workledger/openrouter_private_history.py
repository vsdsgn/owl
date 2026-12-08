"""Private, offline OWL tool-loss history -> OpenRouter request with verifiable prefix.

Input is an independently verified OWL text-handoff directory, including full
hash-only source evidence. This module never transmits history, runs tools,
logs message content, or copies credentials. The JSON request is PRIVATE text.
"""
import os
import shutil
import tempfile
from pathlib import Path

from .assets import MAX_ZIP_BYTES, unpack_bundle
from .openrouter_probe import ALLOWED_MODEL
from .portable import _decode, canonical, digest
from .router import _source
from .text_handoff import FILES as TEXT_FILES, verify_text_handoff
from .vendor_requests import build_request

SCHEMA = "owl-openrouter-private-history-request-1"
EXPECTED = frozenset({"text-source", "request.json", "receipt.json", "READY.json"})
MAX_REQUEST = 128 * 1024
MAX_RECEIPT = 16384
MAX_TOKENS = 384


def _private_regular(path, *, directory=False):
    p = Path(path)
    if p.is_symlink() or (not p.is_dir() if directory else not p.is_file()):
        raise ValueError("private regular path required")
    return p


def _compute(root):
    root = _private_regular(root, directory=True)
    if {p.name for p in root.iterdir()} != EXPECTED:
        raise ValueError("unexpected provider handoff inventory")
    handoff = _private_regular(root / "text-source", directory=True)
    if {p.name for p in handoff.iterdir()} != TEXT_FILES:
        raise ValueError("unexpected text-source inventory")
    proof = verify_text_handoff(handoff)
    source_bytes = _source(handoff / "source.owlpack", MAX_ZIP_BYTES)
    text_bytes = _source(handoff / "text.owlpack", MAX_ZIP_BYTES)
    envelope, assets, _ = unpack_bundle(handoff / "text.owlpack")
    if assets or envelope["tool_events"] or envelope["attachments"]:
        raise ValueError("tool state or attachments in request source")
    if proof["messages"] != len(envelope["messages"]) or proof["tool_evidence_not_transferred"] < 1:
        raise ValueError("source proof and history disagree")

    native = build_request(envelope, "openrouter", ALLOWED_MODEL,
                           max_output_tokens=MAX_TOKENS)
    request = dict(native["body"], stream=False, tool_choice="none",
                   reasoning={"enabled": False}, usage={"include": True})
    raw = canonical(request)
    if len(raw) > MAX_REQUEST:
        raise ValueError("private conversation exceeds bounded provider request")
    req_bytes = _source(root / "request.json", MAX_REQUEST)
    if req_bytes != raw:
        raise ValueError("provider request changed from verified OWL source")
    receipt = {
        "schema": SCHEMA,
        "model": ALLOWED_MODEL,
        "source_archive_sha256": digest(source_bytes),
        "text_archive_sha256": digest(text_bytes),
        "request_sha256": digest(raw),
        "source_messages": len(envelope["messages"]),
        "source_tool_records_omitted": proof["tool_evidence_not_transferred"],
        "explicit_plaintext_acknowledged": True,
        "explicit_tool_loss_acknowledged": True,
        "source_goal_sha256": digest(envelope["goal"].encode("utf-8")),
        "provider_post_attempts": 0,
        "provider_request_sent": False,
        "source_conversation_is_private": True,
        "public_upload_permitted": False,
        "network_permitted": False,
        "tool_replay_permitted": False,
        "native_session_resumed": False,
        "provider_response_received": False,
        "authenticity_verified": False,
    }
    return receipt


def verify_request(directory):
    root = _private_regular(directory, directory=True)
    expected = _compute(root)
    receipt = _decode(_source(root / "receipt.json", MAX_RECEIPT))
    if receipt != expected:
        raise ValueError("OpenRouter private history receipt mismatch")
    ready = _decode(_source(root / "READY.json", 4096))
    files = {
        "request.json": _source(root / "request.json", MAX_REQUEST),
        "receipt.json": _source(root / "receipt.json", MAX_RECEIPT),
    }
    for name in TEXT_FILES:
        files["text-source/" + name] = _source(root / "text-source" / name,
                                             MAX_ZIP_BYTES if name.endswith(".owlpack") else MAX_RECEIPT)
    expected_ready = {
        "schema": "owl-openrouter-private-ready-1",
        "files": {name: digest(data) for name, data in files.items()},
        "network_permitted": False,
    }
    if ready != expected_ready:
        raise ValueError("OpenRouter private history READY mismatch")
    return {
        "status": "VERIFIED_PRIVATE_REQUEST_OFFLINE",
        "source_messages": expected["source_messages"],
        "tool_records_not_transferred": expected["source_tool_records_omitted"],
        "request_sha256": expected["request_sha256"],
        "network_calls": 0,
        "native_session_resumed": False,
        "public_upload_permitted": False,
    }


def prepare_request(verified_text_directory, output_directory, *,
                    acknowledge_plaintext=False, acknowledge_tool_loss=False):
    # Explicit permission is checked BEFORE reading the source.
    if acknowledge_plaintext is not True or acknowledge_tool_loss is not True:
        raise ValueError("explicit --acknowledge-plaintext and --acknowledge-tool-loss required")
    source = _private_regular(verified_text_directory, directory=True)
    target = Path(output_directory)
    if not target.is_absolute() or target.exists() or target.is_symlink():
        raise ValueError("new absolute destination required")
    parent = _private_regular(target.parent, directory=True)
    if {p.name for p in source.iterdir()} != TEXT_FILES:
        raise ValueError("unexpected verified text input")
    verify_text_handoff(source)
    stage = Path(tempfile.mkdtemp(prefix=".owl-openrouter-private-", dir=parent))
    os.chmod(stage, 0o700)
    published = False
    try:
        inside = stage / "text-source"
        inside.mkdir(mode=0o700)
        for name in TEXT_FILES:
            data = _source(source / name,
                           MAX_ZIP_BYTES if name.endswith(".owlpack") else MAX_RECEIPT)
            path = inside / name
            path.write_bytes(data)
            path.chmod(0o600)
        verify_text_handoff(inside)
        envelope, _, _ = unpack_bundle(inside / "text.owlpack")
        native = build_request(envelope, "openrouter", ALLOWED_MODEL,
                               max_output_tokens=MAX_TOKENS)
        request = dict(native["body"], stream=False, tool_choice="none",
                       reasoning={"enabled": False}, usage={"include": True})
        raw = canonical(request)
        if len(raw) > MAX_REQUEST:
            raise ValueError("private conversation exceeds bounded provider request")
        path = stage / "request.json"
        path.write_bytes(raw)
        path.chmod(0o600)
        receipt = _compute_for_staging(stage)
        path = stage / "receipt.json"
        path.write_bytes(canonical(receipt))
        path.chmod(0o600)
        files = {}
        for path in (stage / "request.json", stage / "receipt.json"):
            files[path.name] = digest(path.read_bytes())
        for name in TEXT_FILES:
            files["text-source/" + name] = digest((inside / name).read_bytes())
        path = stage / "READY.json"
        path.write_bytes(canonical({
            "schema": "owl-openrouter-private-ready-1",
            "files": files, "network_permitted": False,
        }))
        path.chmod(0o600)
        verify_request(stage)
        if target.exists() or target.is_symlink():
            raise FileExistsError("destination appeared during staging")
        os.rename(stage, target)
        published = True
        return verify_request(target)
    finally:
        if not published and stage.exists():
            shutil.rmtree(stage)


def _compute_for_staging(root):
    # Compute the same expected receipt without requiring a receipt first.
    # Read no credentials and do not publish source text in result fields.
    root = _private_regular(root, directory=True)
    text_source = _private_regular(root / "text-source", directory=True)
    proof = verify_text_handoff(text_source)
    envelope, _, _ = unpack_bundle(text_source / "text.owlpack")
    native = build_request(envelope, "openrouter", ALLOWED_MODEL,
                           max_output_tokens=MAX_TOKENS)
    request = dict(native["body"], stream=False, tool_choice="none",
                   reasoning={"enabled": False}, usage={"include": True})
    if _source(root / "request.json", MAX_REQUEST) != canonical(request):
        raise ValueError("private request mismatch")
    return {
        "schema": SCHEMA,
        "model": ALLOWED_MODEL,
        "source_archive_sha256": digest(_source(text_source/"source.owlpack", MAX_ZIP_BYTES)),
        "text_archive_sha256": digest(_source(text_source/"text.owlpack", MAX_ZIP_BYTES)),
        "request_sha256": digest(canonical(request)),
        "source_messages": len(envelope["messages"]),
        "source_tool_records_omitted": proof["tool_evidence_not_transferred"],
        "explicit_plaintext_acknowledged": True,
        "explicit_tool_loss_acknowledged": True,
        "source_goal_sha256": digest(envelope["goal"].encode("utf-8")),
        "provider_post_attempts": 0,
        "provider_request_sent": False,
        "source_conversation_is_private": True,
        "public_upload_permitted": False,
        "network_permitted": False,
        "tool_replay_permitted": False,
        "native_session_resumed": False,
        "provider_response_received": False,
        "authenticity_verified": False,
    }
