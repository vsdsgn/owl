"""Explicit CLI for one real OpenRouter test request. Never auto-executes."""
import argparse
import json
import os

from .openrouter_probe import dry_run, check_live_key_only, run_one_paid_probe


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="owl-openrouter",
        description="One synthetic paid call only with OpenRouter-enforced lifetime $0.25 key cap",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("dry-run", help="No credentials, no network, zero spend")
    sub.add_parser("verify-key", help="Read-only GET /api/v1/key, zero paid inference")
    paid = sub.add_parser("execute", help="Exactly one paid HTTPS call if key safety checks pass")
    paid.add_argument("--output-dir", required=True)
    paid.add_argument("--confirm-paid-one-shot", action="store_true", required=True)
    args = parser.parse_args(argv)

    if args.command == "dry-run":
        result = dry_run()
    elif args.command == "verify-key":
        key = os.environ.get("OWL_OPENROUTER_TEST_KEY", "")
        result = check_live_key_only(key=key)
    else:
        key = os.environ.get("OWL_OPENROUTER_TEST_KEY", "")
        result = run_one_paid_probe(key=key, output_dir=args.output_dir)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
