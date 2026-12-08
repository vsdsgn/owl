"""Offline CLI for self-contained OWL binary bundles."""
import argparse
import json
import os
from pathlib import Path

from .assets import MAX_ASSET_BYTES, pack_bundle, unpack_bundle
from .envelope import validate_envelope
from .portable import _decode, canonical

def _load_assets(envelope, root):
    validate_envelope(envelope)
    root = Path(root)
    if not root.is_dir():
        raise ValueError("asset directory does not exist")
    assets = {}
    for reference in envelope["attachments"]:
        sha = reference["sha256"]
        filename = root / sha
        if filename.is_symlink() or not filename.is_file():
            raise ValueError("missing or symbolic-link asset: " + sha)
        with filename.open("rb") as stream:
            binary = stream.read(MAX_ASSET_BYTES + 1)
            if len(binary) > MAX_ASSET_BYTES:
                raise ValueError("oversized asset: " + sha)
        assets[sha] = binary
    return assets

def _write_new(path, content):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        Path(path).unlink(missing_ok=True)
        raise

def main():
    parser = argparse.ArgumentParser(prog="owl-assets")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("pack")
    create.add_argument("envelope_json")
    create.add_argument("asset_dir")
    create.add_argument("output")
    inspect = actions.add_parser("inspect")
    inspect.add_argument("bundle")
    restore = actions.add_parser("restore")
    restore.add_argument("bundle")
    restore.add_argument("output_dir")
    args = parser.parse_args()
    if args.action == "pack":
        data = Path(args.envelope_json).read_bytes()
        envelope = _decode(data)
        assets = _load_assets(envelope, args.asset_dir)
        manifest = pack_bundle(envelope, assets, args.output)
        report = {"status": "packed", "format": manifest["format"], "assets": len(manifest["assets"])}
    else:
        envelope, assets, manifest = unpack_bundle(args.bundle)
        report = {"status": "verified", "format": manifest["format"], "assets": len(assets), "goal": envelope["goal"], "tool_replay_permitted": False}
        if args.action == "restore":
            output = Path(args.output_dir)
            output.mkdir(mode=0o700, parents=False, exist_ok=False)
            _write_new(output / "envelope.json", canonical(envelope))
            for sha, payload in assets.items():
                _write_new(output / sha, payload)
            report["status"] = "restored"
    print(json.dumps(report, sort_keys=True))

if __name__ == "__main__":
    main()
