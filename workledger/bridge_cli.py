"""Single, offline user workflow: OWL -> provider request -> response -> OWL."""
import argparse
import json

from .bridge import prepare, verify_prepared, accept, verify_accepted


def main():
    parser = argparse.ArgumentParser(prog='owl-bridge')
    actions = parser.add_subparsers(dest='action', required=True)
    prep = actions.add_parser('prepare')
    prep.add_argument('input_owlpack')
    prep.add_argument('provider', choices=['openai', 'openrouter', 'anthropic', 'gemini'])
    prep.add_argument('model')
    prep.add_argument('new_output_directory')
    prep.add_argument('--max-output-tokens', type=int, default=128)
    check = actions.add_parser('verify-prepared')
    check.add_argument('directory')
    append = actions.add_parser('accept')
    append.add_argument('prepared_directory')
    append.add_argument('supplied_response_json')
    append.add_argument('new_output_directory')
    append.add_argument('--allow-reasoning-loss', action='store_true')
    done = actions.add_parser('verify-accepted')
    done.add_argument('directory')
    args = parser.parse_args()
    if args.action == 'prepare':
        result = prepare(args.input_owlpack, args.provider, args.model,
                         args.new_output_directory,
                         max_output_tokens=args.max_output_tokens)
    elif args.action == 'verify-prepared':
        env, report, req = verify_prepared(args.directory)
        result = {'status': 'verified', 'provider': report['provider'],
                  'message_count': len(env['messages']), 'network_permitted': False}
    elif args.action == 'accept':
        result = accept(args.prepared_directory, args.supplied_response_json,
                        args.new_output_directory,
                        allow_reasoning_loss=args.allow_reasoning_loss)
    else:
        env, result = verify_accepted(args.directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
