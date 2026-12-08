"""Isolated real-client QA adapters; never used by product import or export."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tomllib

HISTORY = 'OWL_PROJECT_HISTORY.json'
FILES = ('CLAUDE.md', 'AGENTS.md', 'GEMINI.md', 'TASKS.md', 'tickets.py',
         HISTORY, 'OWL_EXPORT_MANIFEST.json', 'OWL_IMPORT_RECEIPT.json')


def isolated_environment(root):
    env = {key: value for key, value in os.environ.items()
           if key in ('PATH', 'LANG', 'LC_ALL', 'TMPDIR', 'TERM')}
    for key, folder in [('HOME', 'home'), ('XDG_CONFIG_HOME', 'config'),
                        ('XDG_DATA_HOME', 'data'), ('XDG_CACHE_HOME', 'cache'),
                        ('XDG_STATE_HOME', 'state')]:
        path = root / folder
        path.mkdir(mode=0o700)
        env[key] = str(path)
    env['NO_COLOR'] = '1'
    return env


def gemini_policy(path, workspace):
    def pattern(names):
        paths = [p for name in names for p in (name, './' + name, str(workspace / name))]
        return '"file_path"\\s*:\\s*"(?:' + '|'.join(re.escape(p) for p in paths) + ')"'
    text = '[[rule]]\ntoolName = "*"\ndecision = "deny"\npriority = 800\n'
    for tools, names in [(['read_file'], FILES), (['replace', 'write_file'], ['tickets.py'])]:
        text += ('\n[[rule]]\ntoolName = ' + json.dumps(tools) + '\n'
                 "argsPattern = '''" + pattern(names) + "'''\n"
                 'decision = "allow"\npriority = 900\n')
    tomllib.loads(text)
    path.write_text(text)
    path.chmod(0o600)


def prepare_client(agent, root, workspace, prompt, model=None, *, gemini_api_key_env=None, gemini_native_core=None, hermes_runtime=None):
    if gemini_native_core is not None:
        core = Path(gemini_native_core).expanduser().resolve()
        if agent not in ('gemini', 'hermes', 'hermes-cli') or gemini_api_key_env is not None or not core.is_file():
            raise ValueError('select one explicit Gemini credential source and an installed core module')
    workspace = workspace.resolve()
    env = isolated_environment(root)
    if gemini_api_key_env is not None:
        if agent not in ('gemini', 'hermes', 'hermes-cli') or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', gemini_api_key_env):
            raise ValueError('explicit Gemini key environment variable name required')
        key = os.environ.get(gemini_api_key_env)
        if not key:
            raise ValueError('selected Gemini key environment variable is empty')
        env['GEMINI_API_KEY'] = key
    if agent == 'gemini':
        profile = root / 'gemini-profile'
        profile.mkdir(mode=0o700)
        env['GEMINI_CLI_HOME'] = str(profile)
        # Native keychain may provide the existing API key. No credentials copied,
        # OAuth profile, corporate Cloud project or user MCP configuration loaded.
        settings = {'security': {'auth': {'selectedType': 'gemini-api-key'}},
                    'general': {'retryFetchErrors': False, 'maxAttempts': 1},
                    'model': {'maxSessionTurns': 8}, 'mcpServers': {}}
        (profile / '.gemini').mkdir(mode=0o700)
        (profile / '.gemini' / 'settings.json').write_text(json.dumps(settings))
        env['GEMINI_CLI_NO_RELAUNCH'] = '1'
        policy = root / 'gemini-policy.toml'
        gemini_policy(policy, workspace)
        command = ['gemini', '--skip-trust', '--approval-mode', 'auto_edit',
                   '--policy', str(policy), '--extensions', '',
                   '--model', model or 'gemini-3.8-flash',
                   '--prompt', prompt, '--output-format', 'stream-json']
    elif agent in ('hermes', 'hermes-cli'):
        runtime = Path(hermes_runtime or '').expanduser().resolve()
        python = runtime / 'venv/bin/python'
        if not (runtime / 'run_agent.py').is_file() or not python.is_file():
            raise ValueError('explicit installed Hermes runtime with venv required')
        home = root / 'hermes-profile'
        home.mkdir(mode=0o700)
        env['HERMES_HOME'] = str(home)
        env['OWL_HERMES_MODEL'] = model or 'gemini-3.8-flash'
        (home / 'config.yaml').write_text(json.dumps({
            'agent': {'api_max_retries': 1}, 'background_review': {'enabled': False}}))
        command = [str(python), str(Path(__file__).with_name('hermes_history_runner.py')),
                   str(runtime), prompt]
        if agent == 'hermes-cli':
            instrument = root / 'cli-instrumentation'
            instrument.mkdir(mode=0o700)
            (instrument / 'sitecustomize.py').write_text(
                'import os\ntry:\n    from hermes_cli_instrumentation import install\n    install()\n'
                'except BaseException:\n    os.write(2, b"Hermes QA guard startup failed\\n")\n    os._exit(78)\n')
            env['PYTHONPATH'] = os.pathsep.join((str(instrument), str(Path(__file__).parent), str(runtime)))
            env['OWL_HERMES_QA_WORKSPACE'] = str(workspace)
            env['OWL_HERMES_QA_EVENTS'] = str(root / 'cli-events.jsonl')
            command = [str(python), str(runtime / 'hermes'), 'chat', '--oneshot',
                       '--quiet', '--safe-mode', '--provider', 'custom',
                       '--model', env['OWL_HERMES_MODEL'], '--toolsets', 'file',
                       '--max-turns', '8', '--run-budget', '150', '--query', prompt]
    elif agent == 'opencode':
        env.update(OPENCODE_DISABLE_AUTOUPDATE='true', OPENCODE_DISABLE_SHARE='true')
        # OpenCode 1.19.5 checks paths relative to its worktree. For a
        # non-Git temporary project that root is '/', so the permission
        # resource is the absolute path WITHOUT its initial slash.
        def resources(name):
            absolute = str(workspace / name)
            return (name, './' + name, absolute, absolute.lstrip('/'))
        permissions = {'*': 'deny', 'read': {'*': 'deny'}, 'edit': {'*': 'deny'}}
        for name in FILES:
            for path in resources(name):
                permissions['read'][path] = 'allow'
        for path in resources('tickets.py'):
            permissions['edit'][path] = 'allow'
        env['OPENCODE_CONFIG_CONTENT'] = json.dumps({'permission': permissions})
        command = ['opencode', 'run', '--pure', '--agent', 'build', '--model',
                   model or 'opencode/beam-free', '--format', 'json', prompt]
    else:
        raise ValueError('unsupported isolated client')
    if gemini_native_core is not None:
        command = ['node', str(Path(__file__).with_name('gemini_native_key.mjs')),
                   str(core), str(Path.home()), *command]
    return command, env


def _history_path(value, workspace):
    if not isinstance(value, str):
        return False
    path = Path(value)
    if not path.is_absolute():
        path = workspace / path
    return path.resolve() == workspace.resolve() / HISTORY


def verify_events(agent, events, workspace):
    """A requested/denied read or a success exit with no task is not acceptance."""
    if agent == 'gemini':
        reads = {e.get('tool_id') for e in events if e.get('type') == 'tool_use'
                 and e.get('tool_name') == 'read_file'
                 and _history_path(e.get('parameters', {}).get('file_path'), workspace)}
        observed = any(e.get('type') == 'tool_result' and e.get('tool_id') in reads
                       and e.get('status') == 'success' and not e.get('error') for e in events)
        final = next((e for e in reversed(events) if e.get('type') == 'result'), {})
        finished = final.get('status') == 'success' and not final.get('error')
    elif agent in ('hermes', 'hermes-cli'):
        observed = any(e.get('type') == 'tool_result' and e.get('tool_name') == 'read_file'
                       and e.get('status') == 'success'
                       and _history_path(e.get('path'), workspace) for e in events)
        final = next((e for e in reversed(events) if e.get('type') == 'result'), {})
        finished = final.get('status') == 'success' and final.get('session_persisted') is True
    else:
        observed = any(e.get('type') == 'tool_use' and e.get('part', {}).get('tool') == 'read'
                       and e['part'].get('state', {}).get('status') == 'completed'
                       and _history_path(e['part']['state'].get('input', {}).get('filePath'), workspace)
                       for e in events)
        finished = any(e.get('type') == 'step_finish' and e.get('part', {}).get('reason') == 'stop'
                       for e in events)
    if any(e.get('type') == 'error' for e in events):
        raise ValueError('native provider/client error; inspect private evidence')
    if not observed:
        raise ValueError('no successful history read observed')
    if not finished:
        raise ValueError('native run did not finish successfully')
    return True


def run_bounded(command, workspace, env, out, err, timeout):
    from workledger.continuation_clients import invoke
    return invoke(command, env, workspace, out, err, timeout)



def metadata_environment(env):
    """Version probes need neither credentials nor the guarded startup hook."""
    if env is None:
        return None
    return {k: v for k, v in env.items() if k in (
        'PATH', 'LANG', 'LC_ALL', 'TMPDIR', 'TERM', 'HOME', 'HERMES_HOME',
        'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_STATE_HOME', 'NO_COLOR')}
