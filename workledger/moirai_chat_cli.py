"""Offline Moirai generic chat import/export, with verified loss receipts."""
import argparse
import json

from .moirai_chat import export_chat, import_chat, verify_package


def main():
    parser = argparse.ArgumentParser(prog='owl-moirai')
    commands = parser.add_subparsers(dest='cmd', required=True)
    inp = commands.add_parser('import-chat')
    inp.add_argument('chat_json')
    inp.add_argument('goal')
    inp.add_argument('new_output_directory')
    out = commands.add_parser('export-chat')
    out.add_argument('owlpack')
    out.add_argument('target_model')
    out.add_argument('new_output_directory')
    out.add_argument('--include-goal', action='store_true')
    verify = commands.add_parser('verify')
    verify.add_argument('directory')
    args = parser.parse_args()
    if args.cmd == 'import-chat':
        result = import_chat(args.chat_json, args.goal, args.new_output_directory)
    elif args.cmd == 'export-chat':
        result = export_chat(args.owlpack, args.target_model,
                             args.new_output_directory, include_goal=args.include_goal)
    else:
        result = verify_package(args.directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
