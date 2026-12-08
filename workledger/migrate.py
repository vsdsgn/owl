"""Explicit, offline migration from v1 envelope archives to v2 bundles."""
from pathlib import Path

from .assets import ASSET_PREFIX, MAX_ASSET_BYTES, pack_bundle
from .envelope import SCHEMA, validate_envelope
from .portable import digest, unpack

def migrate_envelope_v1(source, destination, asset_dir=None):
    source = Path(source)
    destination = Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("in-place archive migration prohibited")
    if destination.exists():
        raise FileExistsError("destination exists; migration will not overwrite")
    record, manifest = unpack(source)
    if record.get("schema") != SCHEMA:
        raise ValueError("only context envelope archives can be migrated")
    validate_envelope(record)
    envelope = {
        "schema": record["schema"], "goal": record["goal"], "source": record["source"],
        "messages": record["messages"], "tool_events": record["tool_events"],
        "attachments": []
    }
    assets = {}
    if record["attachments"] and asset_dir is None:
        raise ValueError("asset directory required for referenced attachments")
    for attachment in record["attachments"]:
        sha = attachment["sha256"]
        if sha in assets:
            raise ValueError("ambiguous duplicate attachment hash")
        source_asset = Path(asset_dir) / sha
        if source_asset.is_symlink() or not source_asset.is_file():
            raise ValueError("missing local content-addressed asset")
        with source_asset.open("rb") as stream:
            data = stream.read(MAX_ASSET_BYTES + 1)
        if len(data) > MAX_ASSET_BYTES or digest(data) != sha:
            raise ValueError("attachment digest or size mismatch")
        assets[sha] = data
        envelope["attachments"].append({
            "uri": ASSET_PREFIX + sha, "sha256": sha,
            "media_type": attachment["media_type"]
        })
    bundle = pack_bundle(envelope, assets, destination)
    return {"source_format": manifest["format"], "destination_format": bundle["format"],
            "attachments": len(assets), "source_preserved": True}
