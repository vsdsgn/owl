"""Explicit opt-in for lossy hidden-reasoning omission; never contacts provider."""
import argparse
import json
from .provider_response_projection import project_to_directory


def main():
    parser = argparse.ArgumentParser(prog='owl-provider-response')
    parser.add_argument('provider', choices=('openai', 'openrouter'))
    parser.add_argument('original_owlpack')
    parser.add_argument('local_response_json')
    parser.add_argument('new_output_directory')
    parser.add_argument('--allow-reasoning-loss', action='store_true')
    args = parser.parse_args()
    result = project_to_directory(
        args.provider, args.original_owlpack, args.local_response_json,
        args.new_output_directory,
        allow_reasoning_loss=args.allow_reasoning_loss)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
