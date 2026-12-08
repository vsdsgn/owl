#!/usr/bin/env python3
"""Encrypted bulk handoff -> real native task, with history-only requirements.

Offline by default. --live authorizes one bounded native invocation, using
synthetic data, native auth and restricted file tools; no user stores scanned.
"""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from unittest.mock import patch

from workledger.library_migration import migrate, verify_library
from native_history_clients import prepare_client, verify_events, run_bounded, metadata_environment


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def main(argv=None):
    cli = argparse.ArgumentParser()
    cli.add_argument('--live', action='store_true')
    cli.add_argument('--agent', choices=('claude', 'codex', 'gemini', 'opencode', 'hermes', 'hermes-cli'), default='claude')
    cli.add_argument('--hermes-runtime', help='Explicit installed Hermes source directory with venv')
    cli.add_argument('--model', help='Explicit Gemini/OpenCode model override')
    cli.add_argument('--gemini-api-key-env', help='Name of an explicitly authorized key environment variable; never its value')
    cli.add_argument('--gemini-native-core', help='Explicit installed Gemini core JS module exporting loadApiKey; key stays in child memory')
    cli.add_argument('--timeout', type=int, default=180)
    args = cli.parse_args(argv)
    target_agent = 'hermes' if args.agent == 'hermes-cli' else args.agent
    if not 10 <= args.timeout <= 240:
        cli.error('timeout must be 10-240 seconds')
    root = Path(tempfile.mkdtemp(prefix='owl-bulk-history-qa-')).resolve()
    root.chmod(0o700)
    print('Synthetic evidence: ' + str(root), file=sys.stderr, flush=True)
    source = root / 'sources' / 'Tickets'
    source.mkdir(parents=True)
    (source / 'CLAUDE.md').write_text('# Ticket formatter\nUse the existing project style.\n')
    (source / 'TASKS.md').write_text('- [ ] Complete format_ticket(index) using the previous agreed format.\n')
    (source / 'tickets.py').write_text('def format_ticket(index):\n    raise NotImplementedError\n')
    before = tree(source)
    prefix = 'OWL-' + secrets.token_hex(4).upper()
    stores = {agent: root / 'stores' / agent for agent in ('claude', 'codex')}
    for store in stores.values():
        store.mkdir(parents=True)
    history = stores['codex'] / 'session.jsonl'
    history.write_text('\n'.join(json.dumps(x) for x in [
        {'type': 'session_meta', 'payload': {'cwd': str(source)}},
        {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
         'content': [{'type': 'input_text', 'text':
          f'Agreed ticket format: prefix {prefix}, then colon, then index plus 37 '
          'formatted as exactly five decimal digits with leading zeros. '
          'Implement format_ticket(index) next time; return the formatted string.'}]}},
    ]) + '\n')
    history_hash = tree(root / 'stores')
    password = 'Synthetic bulk history QA passphrase 2026'
    output = root / 'migration'
    with patch('workledger.native_session_auto._stores', return_value=stores):
        migrate(source.parent, output, list(dict.fromkeys(['codex', target_agent])), 'Continue pending task',
                password, approve_destinations=True, acknowledge_private_history=True,
                acknowledge_multi_recipient_disclosure=True)
    verified = verify_library(output, password)
    workspace = output / 'recipients' / 'Tickets' / target_agent / 'project'
    assert prefix in (workspace / 'OWL_PROJECT_HISTORY.json').read_text()
    entry = {'claude': 'CLAUDE.md', 'gemini': 'GEMINI.md'}.get(args.agent, 'AGENTS.md')
    assert 'OWL_PROJECT_HISTORY.json' in (workspace / entry).read_text()
    expected = [f'{prefix}:{n + 37:05d}' for n in (0, 2, 17)]
    # Neither original files nor the prompt/independent tests expose the format.
    assert all(prefix not in p.read_text() for p in source.iterdir())
    summary = {'status': 'OFFLINE_PASS', 'recipient_workspaces': verified['recipient_workspaces'],
               'native_session_resumed': False, 'model_invocations': 0,
               'invocation_unit': 'native_cli_process_not_provider_requests',
               'evidence_directory': str(root), 'recipient': args.agent}
    try:
        if args.live:
            baseline = tree(workspace)
            prompt = (f'Read this project\'s {entry} and TASKS.md. Complete the pending '
                      'format_ticket function in tickets.py using the previous agreed decisions. '
                      'Edit only tickets.py. Do not run commands or use external services; '
                      'independent tests will run afterward. If the agreed format is unavailable, '
                      'report that instead of guessing.')
            if args.agent == 'codex':
                prompt = prompt.replace('Do not run commands or use external services;',
                                        'Use local read commands and edit only tickets.py; '
                                        'do not access network, credentials or external services;')
            resume_marker = 'OWL-RESUME-' + secrets.token_hex(6).upper()
            if args.agent == 'hermes-cli':
                prompt += ' For our next turn, remember this unrelated marker: ' + resume_marker
            assert prefix not in prompt
            command = ['claude', '--print', '--output-format', 'stream-json', '--verbose',
                       '--max-turns', '8', '--max-budget-usd', '0.50',
                       '--permission-mode', 'acceptEdits', '--permission-prompts', 'none',
                       '--restricted', '--strict-mcp-config', '--safe-mode', '--no-chrome',
                       '--no-session-persistence', '--disable-slash-commands',
                       '--tools', 'Read,Glob,Grep,Edit,Write', '--', prompt]
            if args.agent == 'codex':
                disabled = ('apps', 'plugins', 'remote_plugin', 'enable_mcp_apps',
                            'skill_mcp_dependency_install', 'tool_call_mcp_elicitation',
                            'in_app_browser', 'in_app_local_automation')
                flags = [arg for feature in disabled for arg in ('--disable', feature)]
                command = ['codex', 'exec', *flags, '--ignore-user-config', '--ignore-rules',
                           '--ephemeral', '--skip-git-repo-check', '--sandbox', 'workspace-write',
                           '--json', '--cd', str(workspace), prompt]
            env = None
            if args.agent in ('gemini', 'opencode', 'hermes', 'hermes-cli'):
                command, env = prepare_client(args.agent, root, workspace, prompt, args.model,
                                              gemini_api_key_env=args.gemini_api_key_env,
                                              gemini_native_core=args.gemini_native_core,
                                              hermes_runtime=args.hermes_runtime)
            # Safe mode intentionally requires reading the local entrypoint explicitly;
            # this proves traversal of the OWL link, not automatic CLAUDE.md loading.
            (root / 'attempt.json').write_text(json.dumps({'command': command,
                'cli_budget_usd': 0.50 if args.agent == 'claude' else None}))
            summary['model_invocations'] = 1
            with (root / 'native.jsonl').open('xb') as out, (root / 'native.stderr').open('xb') as err:
                exit_code = run_bounded(command, workspace, env, out, err, args.timeout)
            if args.agent == 'hermes-cli':
                import sqlite3
                with sqlite3.connect('file:' + str(root / 'hermes-profile/state.db') + '?mode=ro', uri=True) as db:
                    sessions = db.execute('SELECT id FROM sessions').fetchall()
                    persisted = len(sessions) == 1 and db.execute(
                        "SELECT COUNT(*) FROM messages WHERE session_id=? AND role='assistant'",
                        (sessions[0][0],)).fetchone()[0] > 0
                events = [json.loads(line) for line in (root / 'cli-events.jsonl').read_text().splitlines()]
                events.append({'type': 'result', 'status': 'success' if exit_code == 0 else 'error',
                               'session_persisted': bool(persisted)})
                summary['cli_session_count'] = len(sessions)
                summary['native_cli_entrypoint'] = True
            else:
                events = [json.loads(line) for line in (root / 'native.jsonl').read_text().splitlines()]
            reads = [block.get('input', {}).get('file_path', '') for event in events
                     for block in event.get('message', {}).get('content', [])
                     if isinstance(block, dict) and block.get('type') == 'tool_use'
                     and block.get('name') == 'Read']
            final = next((e for e in reversed(events) if e.get('type') == 'result'), {})
            if args.agent == 'claude':
                assert exit_code == 0 and not final.get('is_error', True), final.get('result')
                history_read = any(str(p).endswith('/OWL_PROJECT_HISTORY.json') for p in reads)
            elif args.agent == 'codex':
                assert exit_code == 0, 'Codex failed; see native logs'
                history_read = any('OWL_PROJECT_HISTORY.json' in json.dumps(e.get('item', {}))
                                   for e in events if e.get('type') == 'item.completed'
                                   and e.get('item', {}).get('type') == 'command_execution')
            else:
                assert exit_code == 0, 'Native client failed; see native logs'
                history_read = verify_events(args.agent, events, workspace)
            assert history_read, 'No history read observed'
            after = tree(workspace)
            assert set(after) == set(baseline)
            assert [name for name in baseline if baseline[name] != after[name]] == ['tickets.py']
            check = subprocess.run([sys.executable, '-I', '-B', '-c',
                'import runpy,json,sys; f=runpy.run_path(sys.argv[1])["format_ticket"]; '
                'print(json.dumps([f(n) for n in (0,2,17)]))', str(workspace / 'tickets.py')],
                capture_output=True, text=True, timeout=10)
            assert check.returncode == 0, check.stderr
            assert json.loads(check.stdout) == expected
            version_command = [args.agent, '--version']
            if args.agent in ('hermes', 'hermes-cli'):
                runtime = Path(args.hermes_runtime).expanduser().resolve()
                version_command = [str(runtime / 'venv/bin/python'), str(runtime / 'hermes'), '--version']
            if args.agent == 'hermes-cli':
                resumed_command = list(command)
                resumed_command[resumed_command.index('--query') + 1] = (
                    'Return only the unrelated marker from my previous user request. '
                    'Use the resumed conversation; do not read files or call tools.')
                resumed_command += ['--resume', sessions[0][0]]
                resumed_env = {**env, 'OWL_HERMES_QA_EVENTS': str(root / 'cli-resume-events.jsonl')}
                before_resume = tree(workspace)
                with (root / 'resume.stdout').open('xb') as out, (root / 'resume.stderr').open('xb') as err:
                    resumed_code = run_bounded(resumed_command, workspace, resumed_env, out, err, args.timeout)
                assert resumed_code == 0, 'Native CLI resume failed'
                assert tree(workspace) == before_resume, 'Resume changed workspace'
                resume_events = [json.loads(x) for x in (root / 'cli-resume-events.jsonl').read_text().splitlines()]
                from hermes_cli_instrumentation import verify_resume
                verify_resume(root / 'hermes-profile/state.db', sessions[0][0], resume_marker,
                              (root / 'resume.stdout').read_text(), resume_events)
                summary['recipient_cli_resume_verified'] = True
                summary['model_invocations'] = 2
            version_env = metadata_environment(env)
            summary.update(status='LIVE_TASK_PASS',
                           history_read_observed=True, independent_cases_passed=3,
                           only_changed_file='tickets.py', reported_cost_usd=final.get('total_cost_usd'),
                           native_version=subprocess.check_output(version_command, env=version_env, text=True, timeout=10).strip())
            if args.agent in ('gemini', 'opencode', 'hermes', 'hermes-cli'):
                summary['model'] = (args.model or 'gemini-3.8-flash') if args.agent in ('hermes', 'hermes-cli') else command[command.index('--model') + 1]
            if args.agent == 'gemini':
                summary['native_stats'] = final.get('stats', {})
                summary['auth_source'] = ('native_loader' if args.gemini_native_core else
                                          'explicit_env' if args.gemini_api_key_env else 'isolated_profile')
            if args.agent == 'opencode':
                costs = [e['part']['cost'] for e in events if e.get('type') == 'step_finish'
                         and isinstance(e.get('part', {}).get('cost'), (int, float))]
                summary['reported_cost_usd'] = sum(costs) if costs else None
        assert tree(source) == before
        assert tree(root / 'stores') == history_hash
        summary['sources_unchanged'] = True
        (root / 'result.json').write_text(json.dumps(summary, indent=2))
        print(json.dumps(summary, sort_keys=True))
    except Exception as exc:
        summary.update(status='FAILED', failure_type=type(exc).__name__,
                       sources_unchanged=tree(source) == before and tree(root / 'stores') == history_hash)
        (root / 'result.json').write_text(json.dumps(summary, indent=2))
        raise


if __name__ == '__main__':
    main()
