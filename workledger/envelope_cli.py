"""Portable generic context envelope CLI; no external model calls."""
import argparse
import json
import os
import tempfile
from pathlib import Path
from .envelope import validate_envelope, restore_envelope
from .portable import canonical, pack, MAX_BYTES, _decode

def _private_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".owl-restore-", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        temp = None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser(description="OWL context envelope CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export")
    export.add_argument("input_json")
    export.add_argument("archive")
    inspect = sub.add_parser("inspect")
    inspect.add_argument("archive")
    restore = sub.add_parser("restore")
    restore.add_argument("archive")
    restore.add_argument("output_json")
    args = parser.parse_args()
    if args.command == "export":
        source = Path(args.input_json)
        if source.stat().st_size > MAX_BYTES:
            raise ValueError("envelope input too large")
        raw = source.read_bytes()
        record = _decode(raw)
        validate_envelope(record)
        pack(record, args.archive)
        result = {"exported": str(args.archive), "schema": record["schema"]}
    else:
        loaded = restore_envelope(args.archive)
        record = loaded["envelope"]
        result = {"schema": record["schema"], "messages": len(record["messages"]), "tool_events": len(record["tool_events"]), "attachments": len(record["attachments"]), "tool_replay_permitted": False}
        if args.command == "restore":
            _private_write(args.output_json, canonical(record))
            result["restored"] = str(args.output_json)
    print(json.dumps(result, ensure_ascii=False))

if __name__ == "__main__":
    main()
