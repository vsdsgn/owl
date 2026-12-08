"""Operator CLI for resumable OWL model handoffs.

Mock-step NEVER sends network requests and is always labelled as mock.
"""
import argparse
import json
import os
from .journal import advance_journal, create_journal, inspect_journal

def _demo_transport(body, key):
    return {
        "model": body["model"],
        "choices": [{"message": {"content": "[SYNTHETIC MOCK] " + body["model"] + " continued"}}],
        "usage": {"cost": 0.001, "total_tokens": 12},
    }

def main():
    parser = argparse.ArgumentParser(description="OWL isolated journal CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("init", "status", "mock-step", "real-step"):
        child = sub.add_parser(command)
        child.add_argument("archive")
        if command == "real-step":
            child.add_argument("--confirm-synthetic-external", action="store_true")
    args = parser.parse_args()
    if args.command == "init":
        state = create_journal(args.archive)
        result = {"phase": state["phase"], "models": state["models"], "real_inference": False}
    elif args.command == "status":
        state = inspect_journal(args.archive)
        result = {"phase": state["phase"], "completed": state["next_index"], "total": len(state["models"]), "transports": [s["transport"] for s in state["steps"]], "real_inference": any(s["transport"] == "openrouter" for s in state["steps"])}
    elif args.command == "mock-step":
        # Dummy key is scoped to this process and only used by the injected mock.
        # Explicitly not compatible with or equivalent to provider verification.
        os.environ["OPENROUTER_API_KEY"] = "synthetic-mock-key"
        os.environ["OWL_ALLOW_LIVE_SYNTHETIC"] = "YES"
        result = advance_journal(args.archive, execute=True, transport=_demo_transport)
    else:
        if not args.confirm_synthetic_external:
            parser.error("real-step requires --confirm-synthetic-external")
        result = advance_journal(args.archive, execute=True)
    print(json.dumps(result, ensure_ascii=False))

if __name__ == "__main__":
    main()
