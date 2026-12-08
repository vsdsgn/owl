"""Single entrypoint for explicitly selected offline OWL N-to-N text routes."""
import argparse
import json

from .router import SOURCES, TARGETS, capabilities, route, verify
from .route_loss import ALLOWED
from .route_bundle import pack_route, unpack_route, verify_bundle
from .route_crypto import encrypt_bundle, decrypt_bundle
from .route_support import REQUIREMENTS, assess, support_matrix
from .native_export import export_native, verify_native, FORMAT_TO_MOIRAI
from .native_diagnostic import diagnose_native
from .codex_history_candidate import stage_candidate, verify_candidate
from .claude_visible_projection import export_claude_visible, verify_claude_visible
from .text_handoff import export_text_handoff, verify_text_handoff
from .claude_codex_handoff import create_handoff, verify_handoff
from .openrouter_private_history import prepare_request, verify_request
from .next_agent_handoff import prepare_next_agent, verify_next_agent


def main():
    parser = argparse.ArgumentParser(prog='owl-route')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('capabilities')
    sub.add_parser('matrix')
    check = sub.add_parser('check')
    check.add_argument('source_adapter', choices=SOURCES)
    check.add_argument('target_adapter', choices=TARGETS)
    check.add_argument('--require', choices=REQUIREMENTS, default='offline-text')
    to = sub.add_parser('convert')
    to.add_argument('source_adapter', choices=SOURCES)
    to.add_argument('input_file')
    to.add_argument('goal')
    to.add_argument('target_adapter', choices=TARGETS)
    to.add_argument('new_output_directory')
    to.add_argument('--model')
    to.add_argument('--require', choices=REQUIREMENTS, default='offline-text')
    to.add_argument('--include-goal', action='store_true')
    to.add_argument('--allow-loss', action='append', choices=ALLOWED,
                    default=[], help='Explicitly accept one declared loss category (repeatable)')
    valid = sub.add_parser('verify')
    valid.add_argument('route_directory')
    packed = sub.add_parser('pack-route')
    packed.add_argument('verified_route_directory')
    packed.add_argument('new_archive_file')
    archived = sub.add_parser('verify-bundle')
    archived.add_argument('archive_file')
    unpacked = sub.add_parser('unpack-route')
    unpacked.add_argument('archive_file')
    unpacked.add_argument('new_route_directory')
    encrypt = sub.add_parser('encrypt-bundle')
    encrypt.add_argument('verified_archive_file')
    encrypt.add_argument('new_ciphertext_file')
    encrypt.add_argument('--recipient', action='append', required=True)
    decrypt = sub.add_parser('decrypt-bundle')
    decrypt.add_argument('encrypted_archive_file')
    decrypt.add_argument('new_plaintext_archive_file')
    decrypt.add_argument('--identity', required=True)
    native = sub.add_parser('export-native')
    native.add_argument('verified_route_directory')
    native.add_argument('native_format', choices=tuple(FORMAT_TO_MOIRAI))
    native.add_argument('new_output_directory')
    native.add_argument('--moirai-binary', required=True)
    native_check = sub.add_parser('verify-native')
    native_check.add_argument('native_export_directory')
    native_diag = sub.add_parser('diagnose-native')
    native_diag.add_argument('native_export_directory')
    candidate = sub.add_parser('stage-codex-candidate')
    candidate.add_argument('verified_native_export_directory')
    candidate.add_argument('new_candidate_directory')
    candidate_check = sub.add_parser('verify-codex-candidate')
    candidate_check.add_argument('candidate_directory')
    claude_import = sub.add_parser('import-claude-visible')
    claude_import.add_argument('native_session_jsonl')
    claude_import.add_argument('goal')
    claude_import.add_argument('new_output_directory')
    claude_import.add_argument('--verified-source-route')
    claude_import.add_argument('--acknowledge-loss', action='store_true')
    claude_import.add_argument('--acknowledge-plaintext', action='store_true')
    claude_check = sub.add_parser('verify-claude-visible')
    claude_check.add_argument('projection_directory')
    text_handoff = sub.add_parser('project-owl-text')
    text_handoff.add_argument('source_owlpack')
    text_handoff.add_argument('new_output_directory')
    text_handoff.add_argument('--acknowledge-tool-loss', action='store_true')
    text_check = sub.add_parser('verify-owl-text')
    text_check.add_argument('projection_directory')
    cross = sub.add_parser('prepare-claude-to-codex')
    cross.add_argument('native_claude_jsonl')
    cross.add_argument('verified_source_route')
    cross.add_argument('goal')
    cross.add_argument('new_output_directory')
    cross.add_argument('--moirai-binary', required=True)
    cross.add_argument('--model', default='gpt-5')
    cross.add_argument('--acknowledge-loss', action='store_true')
    cross.add_argument('--acknowledge-plaintext', action='store_true')
    cross.add_argument('--acknowledge-tool-loss', action='store_true')
    cross_check = sub.add_parser('verify-claude-to-codex')
    cross_check.add_argument('handoff_directory')
    op = sub.add_parser('prepare-owl-to-openrouter')
    op.add_argument('verified_text_handoff_directory')
    op.add_argument('new_private_request_directory')
    op.add_argument('--acknowledge-plaintext', action='store_true')
    op.add_argument('--acknowledge-tool-loss', action='store_true')
    op_check = sub.add_parser('verify-owl-to-openrouter')
    op_check.add_argument('private_request_directory')
    next_agent = sub.add_parser('prepare-next-agent')
    next_agent.add_argument('verified_first_hop_directory')
    next_agent.add_argument('new_second_hop_directory')
    next_agent.add_argument('--provider', choices=('openrouter', 'openai',
                                                   'anthropic', 'gemini'),
                            required=True)
    next_agent.add_argument('--model', required=True)
    next_agent.add_argument('--goal', required=True)
    next_agent.add_argument('--acknowledge-plaintext', action='store_true')
    second_check = sub.add_parser('verify-next-agent')
    second_check.add_argument('second_hop_directory')
    args = parser.parse_args()
    if args.command == 'capabilities':
        result = capabilities()
    elif args.command == 'matrix':
        result = support_matrix()
    elif args.command == 'check':
        result = assess(args.source_adapter, args.target_adapter, require=args.require)
    elif args.command == 'verify':
        result = verify(args.route_directory)
    elif args.command == 'pack-route':
        result = pack_route(args.verified_route_directory, args.new_archive_file)
    elif args.command == 'verify-bundle':
        result = verify_bundle(args.archive_file)
    elif args.command == 'unpack-route':
        result = unpack_route(args.archive_file, args.new_route_directory)
    elif args.command == 'encrypt-bundle':
        result = encrypt_bundle(args.verified_archive_file,
                                args.new_ciphertext_file, args.recipient)
    elif args.command == 'decrypt-bundle':
        result = decrypt_bundle(args.encrypted_archive_file,
                                args.new_plaintext_archive_file, args.identity)
    elif args.command == 'export-native':
        result = export_native(args.verified_route_directory, args.native_format,
                               args.moirai_binary, args.new_output_directory)
    elif args.command == 'verify-native':
        result = verify_native(args.native_export_directory)
    elif args.command == 'diagnose-native':
        result = diagnose_native(args.native_export_directory)
    elif args.command == 'stage-codex-candidate':
        result = stage_candidate(args.verified_native_export_directory,
                                 args.new_candidate_directory)
    elif args.command == 'verify-codex-candidate':
        result = verify_candidate(args.candidate_directory)
    elif args.command == 'import-claude-visible':
        result = export_claude_visible(
            args.native_session_jsonl, args.goal, args.new_output_directory,
            acknowledge_loss=args.acknowledge_loss,
            acknowledge_plaintext=args.acknowledge_plaintext,
            verified_route_directory=args.verified_source_route)
    elif args.command == 'verify-claude-visible':
        result = verify_claude_visible(args.projection_directory)
    elif args.command == 'project-owl-text':
        result = export_text_handoff(args.source_owlpack,
                                    args.new_output_directory,
                                    acknowledge_tool_loss=args.acknowledge_tool_loss)
    elif args.command == 'verify-owl-text':
        result = verify_text_handoff(args.projection_directory)
    elif args.command == 'prepare-claude-to-codex':
        result = create_handoff(
            args.native_claude_jsonl, args.verified_source_route, args.goal,
            args.moirai_binary, args.new_output_directory,model=args.model,
            acknowledge_loss=args.acknowledge_loss,
            acknowledge_plaintext=args.acknowledge_plaintext,
            acknowledge_tool_loss=args.acknowledge_tool_loss)
    elif args.command == 'verify-claude-to-codex':
        result = verify_handoff(args.handoff_directory)
    elif args.command == 'prepare-owl-to-openrouter':
        result = prepare_request(
            args.verified_text_handoff_directory,
            args.new_private_request_directory,
            acknowledge_plaintext=args.acknowledge_plaintext,
            acknowledge_tool_loss=args.acknowledge_tool_loss)
    elif args.command == 'verify-owl-to-openrouter':
        result = verify_request(args.private_request_directory)
    elif args.command == 'prepare-next-agent':
        result = prepare_next_agent(
            args.verified_first_hop_directory,
            args.new_second_hop_directory, args.provider, args.model, args.goal,
            acknowledge_plaintext=args.acknowledge_plaintext)
    elif args.command == 'verify-next-agent':
        result = verify_next_agent(args.second_hop_directory)
    else:
        result = route(
            args.source_adapter, args.input_file, args.goal,
            args.target_adapter, args.new_output_directory,
            model=args.model, include_goal=args.include_goal,
            allow_loss=args.allow_loss, required_capability=args.require)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
