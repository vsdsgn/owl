"""OWL bundle v2: self-contained, content-addressed attachments.

All asset URIs are local and inert. No network fetch, extraction, tool replay
or path traversal is allowed. v1 packs remain readable by portable.unpack.
"""
import os
import tempfile
import zipfile
from pathlib import Path

from .envelope import validate_envelope
from .portable import canonical, digest, _decode, _bounded_read

FORMAT = "owl-asset-bundle"
VERSION = 2
ASSET_PREFIX = "owl-asset:sha256:"
MAX_ASSETS = 32
MAX_ASSET_BYTES = 2 * 1024 * 1024
MAX_CONTEXT_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 12 * 1024 * 1024
MAX_MANIFEST_BYTES = 32768
MAX_ZIP_BYTES = MAX_TOTAL_BYTES + 65536
HEADER = "bundle-manifest.json"
CONTEXT = "context.json"

def _asset_info(envelope, assets):
    validate_envelope(envelope)
    if not isinstance(assets, dict) or len(assets) > MAX_ASSETS:
        raise ValueError("invalid asset collection")
    attachments = envelope["attachments"]
    if len(attachments) != len(assets):
        raise ValueError("every referenced attachment must be bundled exactly once")
    seen = set()
    entries = []
    total = 0
    for ref in attachments:
        asset_hash = ref["sha256"]
        if ref["uri"] != ASSET_PREFIX + asset_hash or asset_hash in seen:
            raise ValueError("only unique content-addressed local references are allowed")
        seen.add(asset_hash)
        if asset_hash not in assets or not isinstance(assets[asset_hash], bytes):
            raise ValueError("missing binary attachment")
        binary = assets[asset_hash]
        if len(binary) > MAX_ASSET_BYTES or digest(binary) != asset_hash:
            raise ValueError("asset too large or hash mismatch")
        total += len(binary)
        entries.append({"sha256": asset_hash, "size": len(binary), "media_type": ref["media_type"], "path": "assets/" + asset_hash})
    if set(assets) != seen:
        raise ValueError("unreferenced assets are forbidden")
    return sorted(entries, key=lambda entry: entry["sha256"]), total

def pack_bundle(envelope, assets, destination):
    entries, total = _asset_info(envelope, assets)
    context_bytes = canonical(envelope)
    if len(context_bytes) > MAX_CONTEXT_BYTES or len(context_bytes) + total > MAX_TOTAL_BYTES:
        raise ValueError("bundle payload oversized")
    manifest = {"format": FORMAT, "version": VERSION, "context": {"path": CONTEXT, "sha256": digest(context_bytes), "size": len(context_bytes)}, "assets": entries}
    manifest_bytes = canonical(manifest)
    if len(manifest_bytes) > MAX_MANIFEST_BYTES:
        raise ValueError("bundle manifest oversized")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".owl-bundle-", suffix=".tmp", dir=destination.parent, delete=False) as out:
            temporary = Path(out.name)
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(HEADER, manifest_bytes)
            archive.writestr(CONTEXT, context_bytes)
            for entry in entries:
                archive.writestr(entry["path"], assets[entry["sha256"]])
        if temporary.stat().st_size > MAX_ZIP_BYTES:
            raise ValueError("bundle archive oversized")
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        temporary = None
        directory_fd = os.open(destination.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return manifest
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

def unpack_bundle(source):
    source = Path(source)
    if source.stat().st_size > MAX_ZIP_BYTES:
        raise ValueError("bundle archive oversized")
    with zipfile.ZipFile(source) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(infos) < 2 or len(infos) > MAX_ASSETS + 2 or len(names) != len(set(names)):
            raise ValueError("invalid archive entries")
        if HEADER not in names or CONTEXT not in names:
            raise ValueError("bundle lacks required entries")
        for info in infos:
            mode = (info.external_attr >> 16) & 0o170000
            if (info.is_dir() or info.flag_bits & 1 or
                    info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) or
                    mode == 0o120000):
                raise ValueError("unsafe archive entry")
        manifest_bytes = _bounded_read(archive, archive.getinfo(HEADER), MAX_MANIFEST_BYTES)
        manifest = _decode(manifest_bytes)
        if canonical(manifest) != manifest_bytes or not isinstance(manifest, dict) or set(manifest) != {"format", "version", "context", "assets"}:
            raise ValueError("invalid manifest")
        if manifest["format"] != FORMAT or type(manifest["version"]) is not int or manifest["version"] != VERSION:
            raise ValueError("unsupported bundle version")
        entries = manifest["assets"]
        if not isinstance(entries, list) or len(entries) > MAX_ASSETS:
            raise ValueError("invalid asset manifest")
        context_meta = manifest["context"]
        if not isinstance(context_meta, dict) or set(context_meta) != {"path", "sha256", "size"} or context_meta["path"] != CONTEXT:
            raise ValueError("invalid context metadata")
        if type(context_meta["size"]) is not int or not 0 <= context_meta["size"] <= MAX_CONTEXT_BYTES:
            raise ValueError("invalid context size")
        context_bytes = _bounded_read(archive, archive.getinfo(CONTEXT), MAX_CONTEXT_BYTES)
        if len(context_bytes) != context_meta["size"] or digest(context_bytes) != context_meta["sha256"]:
            raise ValueError("context integrity failure")
        envelope = _decode(context_bytes)
        if canonical(envelope) != context_bytes:
            raise ValueError("noncanonical context")
        assets = {}
        expected = {HEADER, CONTEXT}
        total = len(context_bytes)
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {"path", "sha256", "size", "media_type"}:
                raise ValueError("invalid asset metadata")
            sha, size = entry["sha256"], entry["size"]
            if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
                raise ValueError("invalid asset SHA256")
            if entry["path"] != "assets/" + sha or type(size) is not int or not 0 <= size <= MAX_ASSET_BYTES:
                raise ValueError("invalid asset entry")
            if sha in assets or entry["path"] not in names:
                raise ValueError("duplicate or missing asset")
            binary = _bounded_read(archive, archive.getinfo(entry["path"]), MAX_ASSET_BYTES)
            if len(binary) != size or digest(binary) != sha:
                raise ValueError("asset integrity failure")
            assets[sha] = binary
            expected.add(entry["path"])
            total += size
        if set(names) != expected or total > MAX_TOTAL_BYTES:
            raise ValueError("unexpected archive members or payload oversized")
    checked_entries, checked_size = _asset_info(envelope, assets)
    if checked_entries != entries or checked_size != total - len(context_bytes):
        raise ValueError("asset references do not match envelope")
    return envelope, assets, manifest
