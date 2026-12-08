"""Offline OWL -> vendor request -> supplied response CLI. Never sends HTTP."""
import argparse
import json
import os
from pathlib import Path

from .portable import _decode, canonical
from .vendor_requests import append_supplied_response, build_request

MAX_JSON_BYTES = 4 * 1024 * 1024


def _read_json(path):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_JSON_BYTES + 1)
    if len(data) > MAX_JSON_BYTES:
        raise ValueError("JSON input too large")
    return _decode(data)


def _write_new(path, value):
    content = canonical(value)
    if len(content) > MAX_JSON_BYTES:
        raise ValueError("JSON output too large")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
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
    parser = argparse.ArgumentParser(prog="owl-vendor",
        description="Build offline vendor requests or accept supplied responses. No HTTP.")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("envelope_json")
    build.add_argument("provider", choices=["openai", "openrouter", "anthropic", "gemini"])
    build.add_argument("model")
    build.add_argument("output_json")
    build.add_argument("--max-output-tokens", type=int, default=256)
    accept = commands.add_parser("accept")
    accept.add_argument("envelope_json")
    accept.add_argument("provider", choices=["openai", "openrouter", "anthropic", "gemini"])
    accept.add_argument("response_json")
    accept.add_argument("new_output_dir")
    args = parser.parse_args()

    envelope = _read_json(args.envelope_json)
    if args.command == "build":
        request = build_request(envelope, args.provider, args.model,
                                max_output_tokens=args.max_output_tokens)
        _write_new(args.output_json, request)
        result = {"status": "offline-request-built", "provider": args.provider,
                  "network_permitted": False}
    else:
        response = _read_json(args.response_json)
        accepted = append_supplied_response(envelope, args.provider, response)
        output = Path(args.new_output_dir)
        output.mkdir(mode=0o700, parents=False, exist_ok=False)
        try:
            _write_new(output / "envelope.json", accepted["envelope"])
            _write_new(output / "receipt.json", accepted["receipt"])
        except Exception:
            for filename in ("envelope.json", "receipt.json"):
                (output / filename).unlink(missing_ok=True)
            output.rmdir()
            raise
        result = {"status": "supplied-response-accepted",
                  "provider": args.provider,
                  "provenance": "supplied-response-unverified"}
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
