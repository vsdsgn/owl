"""Offline branch/asset/tool-evidence transport; never replay tool calls."""
import argparse
import json

from .structured_history import pack_history, inspect_history, extract_history


def main():
    parser = argparse.ArgumentParser(prog='owl-structured')
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('pack')
    build.add_argument('history_json')
    build.add_argument('assets_directory')
    build.add_argument('new_owlpack')
    verify = commands.add_parser('verify')
    verify.add_argument('owlpack')
    extract = commands.add_parser('extract')
    extract.add_argument('owlpack')
    extract.add_argument('new_output_directory')
    vision = commands.add_parser('project-images')
    vision.add_argument('owlpack')
    vision.add_argument('provider', choices=('openai','openrouter','anthropic','gemini'))
    vision.add_argument('model')
    vision.add_argument('new_output_directory')
    vision.add_argument('--max-output-tokens', type=int, default=128)
    vision.add_argument('--allow-branch-selection', action='store_true')
    check_vision = commands.add_parser('verify-images')
    check_vision.add_argument('directory')
    media = commands.add_parser('project-media', help='image, PDF or Gemini WAV/MP3 audio')
    media.add_argument('owlpack')
    media.add_argument('provider', choices=('openai','openrouter','anthropic','gemini'))
    media.add_argument('model')
    media.add_argument('new_output_directory')
    media.add_argument('--max-output-tokens', type=int, default=128)
    media.add_argument('--allow-branch-selection', action='store_true')
    check_media = commands.add_parser('verify-media')
    check_media.add_argument('directory')
    args = parser.parse_args()
    if args.command in ('project-images','verify-images','project-media','verify-media'):
        from .structured_vision import publish_image_request, verify_image_request
        if args.command in ('project-images', 'project-media'):
            result = publish_image_request(
                args.owlpack,args.provider,args.model,args.new_output_directory,
                max_output_tokens=args.max_output_tokens,
                allow_branch_selection=args.allow_branch_selection)
        else:
            result = verify_image_request(args.directory)
    elif args.command == 'pack':
        result = pack_history(args.history_json, args.assets_directory,
                              args.new_owlpack)
    elif args.command == 'verify':
        _, _, result = inspect_history(args.owlpack)
    else:
        result = extract_history(args.owlpack, args.new_output_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
