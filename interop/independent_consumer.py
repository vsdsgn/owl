"""Independent read-only OWL v2 consumer, deliberately not using workledger.

A tiny reference implementation of the *receiving* side. It uses only Python
stdlib and validates the archive without importing the producer's helpers.
This proves wire-level interop between implementations, not vendor API support.
"""
import hashlib
import json
import re
import zipfile
from pathlib import Path

MAX_ZIP = 12 * 1024 * 1024 + 65536
MAX_CONTEXT = 4 * 1024 * 1024
MAX_ASSET = 2 * 1024 * 1024
MAX_TOTAL = 12 * 1024 * 1024
MAX_MANIFEST = 32768
SHA = re.compile(r"[0-9a-f]{64}\Z")
ROLES = {"system", "developer", "user", "assistant", "tool"}
STATES = {"requested", "completed", "failed"}


def _canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _json(data):
    def unique(pairs):
        output = {}
        for key, value in pairs:
            if key in output:
                raise ValueError("duplicate JSON key")
            output[key] = value
        return output

    def reject_constant(value):
        raise ValueError("nonfinite JSON number")

    value = json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                       parse_constant=reject_constant)
    if _canonical(value) != data:
        raise ValueError("noncanonical JSON")
    return value


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(archive, info, limit):
    if info.file_size > limit:
        raise ValueError("declared entry too large")
    with archive.open(info) as stream:
        data = stream.read(limit + 1)
        if len(data) > limit or stream.read(1):
            raise ValueError("entry too large")
    return data


def consume(source):
    """Validate, then return inert context and binary assets. No extraction."""
    source = Path(source)
    if source.stat().st_size > MAX_ZIP:
        raise ValueError("archive too large")
    with zipfile.ZipFile(source) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)) or not 2 <= len(names) <= 34:
            raise ValueError("invalid archive entry count or duplicates")
        for info in infos:
            mode = (info.external_attr >> 16) & 0o170000
            if (info.is_dir() or info.flag_bits & 1 or
                    info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) or
                    mode == 0o120000):
                raise ValueError("unsafe archive member")
        if "bundle-manifest.json" not in names or "context.json" not in names:
            raise ValueError("not an OWL v2 bundle")
        manifest = _json(_read(archive, archive.getinfo("bundle-manifest.json"), MAX_MANIFEST))
        if not isinstance(manifest, dict) or set(manifest) != {"format", "version", "context", "assets"}:
            raise ValueError("invalid manifest shape")
        if manifest["format"] != "owl-asset-bundle" or type(manifest["version"]) is not int or manifest["version"] != 2:
            raise ValueError("unsupported bundle version")
        context_info = manifest["context"]
        if not isinstance(context_info, dict) or set(context_info) != {"path", "sha256", "size"} or context_info["path"] != "context.json":
            raise ValueError("invalid context metadata")
        context_bytes = _read(archive, archive.getinfo("context.json"), MAX_CONTEXT)
        if type(context_info["size"]) is not int or len(context_bytes) != context_info["size"] or _sha(context_bytes) != context_info["sha256"]:
            raise ValueError("invalid context digest or length")
        envelope = _json(context_bytes)
        if not isinstance(envelope, dict) or set(envelope) != {"schema", "goal", "source", "messages", "tool_events", "attachments"} or envelope["schema"] != "owl-context-envelope-1":
            raise ValueError("invalid envelope")
        if not all(isinstance(envelope[k], str) and 0 < len(envelope[k].strip()) <= limit for k, limit in (("goal", 10000), ("source", 128))):
            raise ValueError("invalid envelope metadata")
        messages, events, refs = envelope["messages"], envelope["tool_events"], envelope["attachments"]
        if (not isinstance(messages, list) or len(messages) > 10000 or
                not isinstance(events, list) or len(events) > 1000 or
                not isinstance(refs, list) or len(refs) > 32):
            raise ValueError("invalid envelope section")
        for msg in messages:
            if (not isinstance(msg, dict) or not {"role", "content"} <= set(msg) or
                    set(msg) - {"role", "content", "extensions"} or
                    msg["role"] not in ROLES or not isinstance(msg["content"], str) or
                    len(msg["content"]) > 100000 or
                    ("extensions" in msg and not isinstance(msg["extensions"], dict))):
                raise ValueError("invalid message")
        ids = set()
        for event in events:
            if (not isinstance(event, dict) or set(event) != {"call_id", "tool_name", "status", "payload"} or
                    not isinstance(event["call_id"], str) or not 0 < len(event["call_id"].strip()) <= 128 or
                    event["call_id"] in ids or not isinstance(event["tool_name"], str) or
                    not 0 < len(event["tool_name"].strip()) <= 128 or
                    event["status"] not in STATES or not isinstance(event["payload"], dict)):
                raise ValueError("invalid tool event")
            ids.add(event["call_id"])
        entries = manifest["assets"]
        if not isinstance(entries, list) or len(entries) > 32 or len(entries) != len(refs):
            raise ValueError("invalid asset index")
        assets = {}
        total = len(context_bytes)
        expected = {"bundle-manifest.json", "context.json"}
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {"sha256", "size", "path", "media_type"}:
                raise ValueError("invalid asset descriptor")
            sha, size = entry["sha256"], entry["size"]
            if (not isinstance(sha, str) or not SHA.fullmatch(sha) or
                    type(size) is not int or not 0 <= size <= MAX_ASSET or
                    entry["path"] != "assets/" + sha or not isinstance(entry["media_type"], str)):
                raise ValueError("invalid asset descriptor values")
            if sha in assets or entry["path"] not in names:
                raise ValueError("missing or repeated asset")
            binary = _read(archive, archive.getinfo(entry["path"]), MAX_ASSET)
            if len(binary) != size or _sha(binary) != sha:
                raise ValueError("corrupt binary attachment")
            assets[sha] = binary
            expected.add(entry["path"])
            total += size
        if set(names) != expected or total > MAX_TOTAL:
            raise ValueError("unexpected archive members or payload oversized")
        if [entry["sha256"] for entry in entries] != sorted(assets):
            raise ValueError("noncanonical asset order")
        seen = set()
        for ref in refs:
            if not isinstance(ref, dict) or set(ref) != {"uri", "sha256", "media_type"}:
                raise ValueError("invalid asset reference")
            sha = ref["sha256"]
            if (not isinstance(sha, str) or sha in seen or sha not in assets or
                    ref["uri"] != "owl-asset:sha256:" + sha or
                    not isinstance(ref["media_type"], str) or
                    not 0 < len(ref["media_type"].strip()) <= 128):
                raise ValueError("unresolved asset reference")
            matching = next(entry for entry in entries if entry["sha256"] == sha)
            if matching["media_type"] != ref["media_type"]:
                raise ValueError("asset media type mismatch")
            seen.add(sha)
    return {"envelope": envelope, "assets": assets, "tool_replay_permitted": False}
