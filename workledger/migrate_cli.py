"""OWL v1 context envelope to v2 local asset bundle migration CLI."""
import argparse
import json
from .migrate import migrate_envelope_v1

def main():
    parser = argparse.ArgumentParser(prog="owl-migrate")
    parser.add_argument("source")
    parser.add_argument("destination")
    parser.add_argument("--asset-dir")
    args = parser.parse_args()
    result = migrate_envelope_v1(args.source, args.destination, args.asset_dir)
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
