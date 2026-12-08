"""CLI for reconstructing a fixed synthetic reply from verified shape-only evidence."""
import argparse
import json
from .openrouter_shape_recovery import (
    recover_synthetic_marker, project_targets, accept_evidence,
    verify_accepted_evidence,
)


def main():
    parser = argparse.ArgumentParser(prog='owl-openrouter-recovery',
        description='Offline fixed-marker recovery from redacted provider diagnostics; no API calls')
    sub = parser.add_subparsers(dest='action', required=True)
    recover = sub.add_parser('recover')
    recover.add_argument('local_evidence_directory')
    recover.add_argument('new_output_directory')
    project = sub.add_parser('project-all')
    project.add_argument('local_owlpack')
    project.add_argument('new_output_directory')
    accepted = sub.add_parser('accept-evidence')
    accepted.add_argument('local_evidence_directory')
    accepted.add_argument('new_output_directory')
    verified = sub.add_parser('verify-acceptance')
    verified.add_argument('acceptance_directory')
    args = parser.parse_args()
    if args.action == 'accept-evidence':
        result = accept_evidence(args.local_evidence_directory, args.new_output_directory)
    elif args.action == 'verify-acceptance':
        result = verify_accepted_evidence(args.acceptance_directory)
    elif args.action == 'recover':
        result = recover_synthetic_marker(args.local_evidence_directory, args.new_output_directory)
    else:
        result = project_targets(args.local_owlpack, args.new_output_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
