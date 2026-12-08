"""Isolated CLI for synthetic OWL bootstrap validation."""
import argparse
import json
from pathlib import Path
from .portable import pack, unpack

def main():
    parser = argparse.ArgumentParser(prog="owl-bootstrap")
    sub = parser.add_subparsers(dest="action", required=True)
    make = sub.add_parser("pack")
    make.add_argument("input")
    make.add_argument("output")
    check = sub.add_parser("verify")
    check.add_argument("archive")
    args = parser.parse_args()
    if args.action == "pack":
        manifest = pack(json.loads(Path(args.input).read_text()), args.output)
        print(json.dumps({"status": "packed", "manifest": manifest}))
    else:
        context, manifest = unpack(args.archive)
        print(json.dumps({"status": "verified", "keys": sorted(context), "sha256": manifest["sha256"]}))

if __name__ == "__main__":
    main()
