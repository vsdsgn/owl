"""Dependency-free .owlpack ZIP container, bounded reads and atomic writes.

SHA-256 detects accidental modification. It does not authenticate a sender.
"""
import hashlib
import json
import os
import tempfile
import zipfile
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024
MAX_MANIFEST_BYTES = 4096
MAX_ARCHIVE_BYTES = MAX_BYTES + 65536
MANIFEST = "manifest.json"
PAYLOAD = "context.json"
_EXPECTED_KEYS = {"format", "version", "payload", "sha256", "size"}

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def _unique_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj

def _invalid_constant(value):
    raise ValueError("non-finite JSON value")

def _decode(data):
    return json.loads(data, object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant)

def _bounded_read(archive, info, limit):
    if info.file_size > limit or info.compress_size > MAX_ARCHIVE_BYTES:
        raise ValueError("archive entry too large")
    with archive.open(info) as stream:
        data = stream.read(limit + 1)
        if len(data) > limit or stream.read(1):
            raise ValueError("archive entry exceeded limit")
        return data

def pack(context, destination):
    if not isinstance(context, dict):
        raise ValueError("context must be a JSON object")
    data = canonical(context)
    if len(data) > MAX_BYTES:
        raise ValueError("context too large")
    manifest = {"format": "owl-bootstrap", "version": 1, "payload": PAYLOAD, "sha256": digest(data), "size": len(data)}
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # NamedTemporaryFile defaults to 0600; replace only after successful write.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".owl-", suffix=".tmp", dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(MANIFEST, canonical(manifest))
            archive.writestr(PAYLOAD, data)
        if temporary.stat().st_size > MAX_ARCHIVE_BYTES:
            raise ValueError("archive too large")
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        temporary = None
        # Persist the rename across a power loss where the filesystem allows it.
        directory_fd = os.open(destination.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return manifest
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

def unpack(source):
    source = Path(source)
    if source.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("archive too large")
    with zipfile.ZipFile(source) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != 2 or set(names) != {MANIFEST, PAYLOAD}:
            raise ValueError("unexpected or duplicate archive entries")
        for info in infos:
            if info.is_dir() or info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError("unsupported archive entry")
        manifest = _decode(_bounded_read(archive, archive.getinfo(MANIFEST), MAX_MANIFEST_BYTES))
        if not isinstance(manifest, dict) or set(manifest) != _EXPECTED_KEYS:
            raise ValueError("invalid manifest structure")
        data = _bounded_read(archive, archive.getinfo(PAYLOAD), MAX_BYTES)
    if manifest.get("format") != "owl-bootstrap" or type(manifest.get("version")) is not int or manifest["version"] != 1:
        raise ValueError("unsupported format")
    if manifest.get("payload") != PAYLOAD or type(manifest.get("size")) is not int or manifest["size"] != len(data) or manifest.get("sha256") != digest(data):
        raise ValueError("integrity check failed")
    context = _decode(data)
    if not isinstance(context, dict) or canonical(context) != data:
        raise ValueError("noncanonical context")
    return context, manifest
