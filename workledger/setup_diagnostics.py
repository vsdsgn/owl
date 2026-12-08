"""Read-only setup checks. Never run clients or inspect their credentials/history."""
import os
import shutil

from .auto_cli import detect
from .connect_manager import LOCAL, GUIDES
from .continuation_clients import hermes_runtime
from .secure_backup import _cryptography


def check_setup(targets=None):
    selected = list(LOCAL if targets is None else targets)
    if not selected or len(set(selected)) != len(selected) or any(t not in LOCAL for t in selected):
        raise ValueError('select known unique local clients')
    common = []
    try:
        _cryptography()
    except (RuntimeError, OSError):
        common.append({'code': 'SECURE_BACKUP_UNAVAILABLE',
                       'next_step': "Install OWL with its secure extra or reinstall from the platform-matching offline bundle."})
    found = detect()['runtimes']
    clients = []
    for name in selected:
        issues = []
        notes = ['Native authentication, client version compatibility and provider availability are not checked.']
        if not found[name]['cli_installed']:
            guide = ('Install Gemini CLI and configure its native personal API-key route.'
                     if name == 'gemini' else GUIDES[name])
            issues.append({'code': 'NATIVE_CLI_MISSING', 'next_step': guide})
        if name == 'hermes':
            try:
                runtime = hermes_runtime()
            except (ValueError, OSError, RuntimeError):
                issues.append({'code': 'HERMES_RUNTIME_UNAVAILABLE',
                               'next_step': 'Install the Hermes runtime or set OWL_HERMES_RUNTIME to its existing directory.'})
            else:
                if not os.access(runtime/'venv/bin/python', os.X_OK):
                    issues.append({'code': 'HERMES_PYTHON_NOT_EXECUTABLE',
                                   'next_step': 'Repair the selected Hermes runtime Python executable.'})
        if name in ('gemini', 'hermes'):
            notes.append('OWL continuation uses the personal Gemini API-key route; native Google sign-in alone is not verified for this route.')
            if shutil.which('node') is None or shutil.which('gemini') is None:
                notes.append('The stored-key bridge requires Node and a supported Gemini CLI layout. An environment-key route is not inspected here.')
        if name == 'opencode':
            notes.append('OWL selects opencode/beam-free; current cost and availability are not checked here.')
        clients.append({'target': name, 'status': 'SETUP_REQUIRED' if issues else 'AUTH_AND_PROVIDER_UNVERIFIED',
                        'issues': issues, 'notes': notes,
                        'local_store_detected': found[name]['local_store_detected']})
    # With no target filter this is an inventory; clients need not all be installed.
    blocked = bool(common or (targets is not None and any(row['issues'] for row in clients)))
    return {'schema': 'owl-setup-check-1', 'status': 'SETUP_REQUIRED' if blocked else 'SETUP_CHECKED',
            'common_issues': common, 'clients': clients,
            'native_auth_checked': False, 'credentials_read': 0, 'history_contents_read': 0,
            'native_commands_executed': 0, 'network_calls': 0, 'model_calls': 0,
            'configuration_changed': False}


def print_setup(report, out):
    print('OWL setup check (local metadata only)', file=out)
    print('  Encrypted backups: ' + ('SETUP_REQUIRED' if report['common_issues'] else 'dependency available'), file=out)
    for issue in report['common_issues']:
        print('  ' + issue['code'] + ': ' + issue['next_step'], file=out)
    for row in report['clients']:
        print('  ' + row['target'] + ': ' + row['status'], file=out)
        for issue in row['issues']:
            print('    ' + issue['code'] + ': ' + issue['next_step'], file=out)
        for note in row['notes']:
            print('    ' + note, file=out)
    print('No sign-in, model or provider-cost check was performed. Files can be prepared for a missing client.', file=out)
