"""Standalone local AI-agent session JSONL to private OWL v2 converter."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from .agent_jsonl import ADAPTERS, import_agent_session
from .assets import pack_bundle, unpack_bundle
from .handoff_cli import write_new
from .portable import canonical, digest, _decode


def import_to_directory(adapter, source, goal, output):
    envelope, report = import_agent_session(adapter, source, goal)
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-agent-', dir=destination.parent) as tmp:
        stage = Path(tmp)
        archive = stage / 'context.owlpack'
        pack_bundle(envelope, {}, archive)
        verified, assets, _ = unpack_bundle(archive)
        if verified != envelope or assets:
            raise ValueError('agent archive verification failure')
        loss = canonical(report)
        write_new(stage / 'loss-report.json', loss)
        ready = canonical({
            'schema': 'owl-agent-ready-1',
            'archive_sha256': digest(archive.read_bytes()),
            'loss_report_sha256': digest(loss),
            'network_permitted': False,
        })
        destination.mkdir(mode=0o700)
        moved = []
        try:
            for name in ('context.owlpack', 'loss-report.json'):
                os.replace(stage / name, destination / name)
                moved.append(destination / name)
            write_new(destination / 'READY.json', ready)
        except BaseException:
            for file in moved:
                file.unlink(missing_ok=True)
            destination.rmdir()
            raise
    return {
        'status': 'imported_text_projection', 'adapter': adapter,
        'messages': len(envelope['messages']), 'full_session_lossless': False,
        'network_permitted': False,
    }


def main():
    parser = argparse.ArgumentParser(prog='owl-agent', description='Import selected local agent JSONL; offline and text-only')
    actions = parser.add_subparsers(dest='action', required=True)
    imp = actions.add_parser('import-jsonl')
    imp.add_argument('adapter', choices=ADAPTERS)
    imp.add_argument('source_jsonl')
    imp.add_argument('goal')
    imp.add_argument('new_output_directory')
    args = parser.parse_args()
    result = import_to_directory(args.adapter, args.source_jsonl, args.goal, args.new_output_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
