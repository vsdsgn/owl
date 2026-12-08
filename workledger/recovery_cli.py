"""Independent-process export and recovery CLI."""
import argparse
import json
from pathlib import Path
from .recovery import checkpoint, recover

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    export = sub.add_parser("export")
    export.add_argument("json_file")
    export.add_argument("owlpack")
    restore = sub.add_parser("recover")
    restore.add_argument("owlpack")
    args = parser.parse_args()
    if args.cmd == "export":
        obj = json.loads(Path(args.json_file).read_text(encoding="utf-8"))
        checkpoint(obj["task"], obj["steps"], args.owlpack)
        print(json.dumps({"exported": args.owlpack}))
    else:
        print(json.dumps(recover(args.owlpack), ensure_ascii=False))

if __name__ == "__main__":
    main()
