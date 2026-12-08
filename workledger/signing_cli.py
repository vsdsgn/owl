"""Ed25519 detached signature CLI."""
import argparse
import json
from .signatures import sign_checkpoint, verify_checkpoint

def main():
    parser = argparse.ArgumentParser(description="Sign and verify OWL checkpoints")
    sub = parser.add_subparsers(dest="command", required=True)
    sign = sub.add_parser("sign")
    sign.add_argument("archive")
    sign.add_argument("--private-key", required=True)
    sign.add_argument("--signature", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("archive")
    verify.add_argument("--public-key", required=True)
    verify.add_argument("--signature", required=True)
    args = parser.parse_args()
    if args.command == "sign":
        result = sign_checkpoint(args.archive, args.private_key, args.signature)
    else:
        result = verify_checkpoint(args.archive, args.public_key, args.signature)
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
