"""Offline Task OS -> OWL checkpoint converter. No production access."""
import argparse
import json
from pathlib import Path
from .taskos_adapter import export_taskos_snapshot

def main():
    parser = argparse.ArgumentParser(description="Import an explicitly provided Task OS JSON export into an OWL checkpoint")
    parser.add_argument("rows_json")
    parser.add_argument("owlpack")
    parser.add_argument("--goal", default="Review Task OS tasks")
    args = parser.parse_args()
    source = Path(args.rows_json)
    if source.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("source too large")
    from .portable import _decode
    rows = _decode(source.read_bytes())
    state = export_taskos_snapshot(rows, args.owlpack, goal=args.goal)
    print(json.dumps({"exported": args.owlpack, "steps": len(state["steps"]), "source": "task-os-json-export", "production_access": False}))

if __name__ == "__main__":
    main()
