"""Local native launchers for verified continuation workspaces.

Read grants cover verified source files and explicitly approved creation paths;
write permission is a separate decision. Client credentials never enter the copy.
"""
import json
import errno
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tomllib

GOOGLE = 'https://generativelanguage.googleapis.com/v1beta/openai/'
FILE_AGENT_MAX_TURNS = 12
GEMINI_MAX_TURNS = 16


def hermes_runtime():
    """Resolve the same runtime for setup diagnostics and native execution."""
    configured = os.environ.get('OWL_HERMES_RUNTIME')
    runtime = (Path(configured) if configured is not None
               else Path.home()/'.hermes/hermes-agent').expanduser().resolve()
    if not (runtime/'venv/bin/python').is_file() or not (runtime/'hermes').is_file():
        raise ValueError('Hermes runtime unavailable; install ~/.hermes/hermes-agent or set OWL_HERMES_RUNTIME')
    return runtime


class NativeSpawnError(OSError):
    """The OS rejected exec: the native executable never started."""

    def __init__(self, error_number):
        super().__init__(error_number, 'native executable could not start')


def isolated_environment(evidence):
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'LC_ALL', 'TMPDIR', 'TERM')}
    for key, name in [('HOME','home'), ('XDG_CONFIG_HOME','config'), ('XDG_DATA_HOME','data'),
                      ('XDG_CACHE_HOME','cache'), ('XDG_STATE_HOME','state')]:
        p = evidence / name
        p.mkdir(mode=0o700)
        env[key] = str(p)
    env['NO_COLOR'] = '1'
    return env


def native_key(command, env):
    key = os.environ.get('GEMINI_API_KEY')
    if key:
        env['GEMINI_API_KEY'] = key
        return command
    binary = shutil.which('gemini')
    if binary:
        bundle = Path(binary).resolve().parent
        for core in sorted(bundle.glob('core-*.js')):
            if 'loadApiKey' in core.read_text():
                return ['node', str(Path(__file__).with_name('native_key.mjs')),
                        str(core), str(Path(os.environ.get('OWL_GEMINI_AUTH_HOME', str(Path.home()))).expanduser().resolve()), *command]
    raise ValueError('Gemini personal API-key auth unavailable; set GEMINI_API_KEY or sign in with Gemini CLI API-key auth')


def approved_new_files(workspace, names):
    from .project_capsule import _name
    if names is None:
        return []
    if not isinstance(names, (list, tuple)) or len(names) > 32 or len(set(names)) != len(names):
        raise ValueError('at most 32 unique new file paths are supported')
    root = workspace.resolve()
    result = []
    for name in names:
        _name(name)
        parts = Path(name).parts
        if (any(part.startswith('.') or part in ('..', '.') for part in parts) or
                any(c in name for c in ('*', '?', ':')) or
                '/'.join(parts) != name or
                parts[-1].upper().startswith('OWL_') or
                parts[-1].upper() in ('AGENTS.MD', 'CLAUDE.MD', 'GEMINI.MD', 'SOUL.MD', 'SKILL.MD',
                                     'SETTINGS.JSON', 'CONFIG.TOML', 'CONFIG.YAML', 'CONFIG.YML',
                                     'MCP.JSON', 'MCP-CONFIG.JSON', 'OPENCODE.JSON', 'OPENCODE.JSONC')):
            raise ValueError('new files must be literal relative source paths, not configuration or instructions')
        path = root / name
        if path.exists() or path.is_symlink():
            raise ValueError('new file already exists: ' + name)
        for parent in path.parents:
            if parent == root:
                break
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                raise ValueError('unsafe new file parent')
        if not path.resolve().is_relative_to(root):
            raise ValueError('new file outside continuation workspace')
        result.append(name)
    if any(name.startswith(other + '/') for name in result for other in result if name != other):
        raise ValueError('new file paths cannot be parents of other new files')
    return sorted(result)


def build(target, workspace, evidence, prompt, allow_write, *, create_files=None):
    workspace = workspace.resolve()
    new_files = approved_new_files(workspace, create_files)
    if new_files and not allow_write:
        raise ValueError('new file creation requires write approval')
    env = isolated_environment(evidence)
    files = sorted(p.relative_to(workspace).as_posix() for p in workspace.rglob('*') if p.is_file())
    # Imported instructions/context and OWL metadata remain immutable to model tools.
    writable = [name for name in files if not Path(name).name.startswith('OWL_')
                and Path(name).name not in ('AGENTS.md','CLAUDE.md','GEMINI.md')]
    files = sorted(set(files) | set(new_files))
    writable = sorted(set(writable) | set(new_files))
    for name in new_files:
        (workspace / name).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target == 'gemini':
        profile = evidence / 'gemini'
        (profile / '.gemini').mkdir(parents=True, mode=0o700)
        env.update(GEMINI_CLI_HOME=str(profile), GEMINI_CLI_NO_RELAUNCH='1')
        (profile / '.gemini/settings.json').write_text(json.dumps({
            'security': {'auth': {'selectedType': 'gemini-api-key'}},
            'general': {'maxAttempts': 1, 'retryFetchErrors': False},
            'model': {'maxSessionTurns': GEMINI_MAX_TURNS}, 'mcpServers': {}}))
        rules = '[[rule]]\ntoolName = "*"\ndecision = "deny"\npriority = 800\n'
        for tools, names in [(['read_file'],files), (['replace','write_file'],writable if allow_write else [])]:
            if not names:
                continue
            for name in names:
                # Gemini uses a conservative regex check; do not quantify a
                # group containing even the noncapturing-group '?' syntax.
                paths = (name, './' + name, str(workspace / name))
                pattern = ('"file_path"\\s*:\\s*"(?:'
                           + '|'.join(re.escape(path) for path in paths) + ')"')
                if len(pattern) > 1000:
                    raise ValueError('Gemini workspace path exceeds bounded exact-policy limit')
                rules += ('\n[[rule]]\ntoolName = ' + json.dumps(tools) + '\nargsPattern = '
                          + json.dumps(pattern, ensure_ascii=False)
                          + '\ndecision = "allow"\npriority = 900\n')
        tomllib.loads(rules)
        policy = evidence / 'policy.toml'
        policy.write_text(rules)
        command = ['gemini','--skip-trust','--approval-mode','auto_edit' if allow_write else 'plan',
                   '--policy',str(policy),'--extensions','','--model','gemini-3.8-flash',
                   '--output-format','stream-json','--prompt',prompt]
        command = native_key(command, env)
    elif target == 'opencode':
        if any(c in str(workspace) + ''.join(files) for c in ('*', '?')):
            raise ValueError('OpenCode policy cannot represent paths containing wildcard characters')
        env.update(OPENCODE_DISABLE_AUTOUPDATE='true', OPENCODE_DISABLE_SHARE='true')
        permissions = {'*':'deny','read':{'*':'deny'},'edit':{'*':'deny'}}
        for kind, names in [('read',files),('edit',writable if allow_write else [])]:
            for name in names:
                absolute = str(workspace/name)
                for value in (name,'./'+name,absolute,absolute.lstrip('/')):
                    permissions[kind][value] = 'allow'
        policy = json.dumps({'permission':permissions})
        # Linux limits a single argv/environment string to 128 KiB. A real
        # project's exact path rules can exceed that even below ARG_MAX.
        if len(policy.encode()) >= 64 * 1024:
            path = evidence / 'opencode-config.json'
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, 'w') as stream:
                stream.write(policy)
            env.update(OPENCODE_CONFIG=str(path), OPENCODE_DISABLE_PROJECT_CONFIG='true')
        else:
            env['OPENCODE_CONFIG_CONTENT'] = policy
        command = ['opencode','run','--pure','--agent','build' if allow_write else 'plan',
                   '--model','opencode/beam-free','--format','json',prompt]
    elif target == 'hermes':
        runtime = hermes_runtime()
        profile = evidence/'hermes'
        profile.mkdir(mode=0o700)
        env.update(HERMES_HOME=str(profile), CUSTOM_BASE_URL=GOOGLE,
                   OWL_NATIVE_POLICY=str(evidence/'file-policy.json'), OWL_NATIVE_EVENTS=str(evidence/'events.jsonl'))
        (evidence/'file-policy.json').write_text(json.dumps({'workspace':str(workspace),
            'read':files,'write':writable if allow_write else []}))
        hook = evidence/'instrumentation'
        hook.mkdir(mode=0o700)
        (hook/'sitecustomize.py').write_text('import os\ntry:\n    from workledger.continuation_hermes import install\n    install()\nexcept BaseException:\n    os._exit(78)\n')
        env['PYTHONPATH'] = os.pathsep.join((str(hook),str(Path(__file__).resolve().parent.parent),str(runtime)))
        command = [str(runtime/'venv/bin/python'),str(runtime/'hermes'),'chat','--oneshot','--quiet','--safe-mode',
                   '--provider','custom','--model','gemini-3.8-flash','--toolsets','file',
                   '--max-turns',str(FILE_AGENT_MAX_TURNS),'--run-budget','140','--query',prompt]
        command = native_key(command, env)
    else:
        raise ValueError('unsupported native client')
    return command, env


def invoke(command, env, workspace, out, err, timeout):
    try:
        process = subprocess.Popen(command, env=env, cwd=workspace, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=err, start_new_session=True)
    except OSError as exc:
        # Never classify errors from wait/cleanup as pre-execution failures.
        # Keep command arguments, environment and private filenames out of UI.
        if (exc.errno not in (errno.E2BIG, errno.ENOEXEC, errno.ENOENT, errno.ENOTDIR, errno.EACCES)
                or exc.filename != os.fspath(command[0])):
            raise
        raise NativeSpawnError(exc.errno) from None
    with process:
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            for sig in (signal.SIGTERM,signal.SIGKILL):
                try:
                    os.killpg(process.pid,sig)
                except ProcessLookupError:
                    pass
            process.wait()
            raise
    return code


def answer(target, raw):
    if target == 'hermes':
        return raw.strip()
    events = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not all(isinstance(e, dict) for e in events):
        return ''
    if any('part' in e and not isinstance(e['part'], dict) for e in events):
        return ''
    if any(e.get('type')=='error' for e in events):
        return ''
    if target == 'gemini':
        finals=[e for e in events if e.get('type')=='result']
        if not finals or finals[-1].get('status')!='success':
            return ''
        if any(e.get('type') == 'message' and not isinstance(e.get('content', ''), str) for e in events):
            return ''
        return ''.join(e.get('content','') for e in events if e.get('type')=='message' and e.get('role')=='assistant')
    if not any(e.get('type')=='step_finish' and e.get('part',{}).get('reason')=='stop' for e in events):
        return ''
    return '\n'.join(e.get('part',{}).get('text','') for e in events if e.get('type')=='text')
