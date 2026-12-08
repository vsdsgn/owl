"""Prepare this frozen RC for offline owner practice on macOS; no model calls.

Run with a local Python 3.11+ and cached platform-matching bundle. This QA
helper deliberately installs no global commands and never changes shell files.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import sqlite3
import subprocess
import sys
import tarfile
import zipfile


WHEEL_SHA = 'd841e18ba526914ba2371d6fa450b99b7ae7a4f32725dfa6fbac65a7df85d379'
MANIFEST_SHA = 'cc15eacdae034ee95ecda06a1708e2d6f7306372c894cc97208e5fdc414fa006'
PRACTICE_SHA = '22f2b02753e9eea4cc4cafff8841e2477fb1da0c58facd2029cc598dc145551b'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rebind_database(db, source):
    """Adapt fixture scope metadata, preserving message/part contents and IDs."""
    old = '/tmp/qa-fixed/live-native/sources/OWL'
    with closing(sqlite3.connect(db)) as conn, conn:
        tables = [r[0] for r in conn.execute("select name from sqlite_master where type='table'")]
        before = {name: conn.execute(f'SELECT * FROM "{name}"').fetchall() for name in tables}
        if {r[0] for r in conn.execute('SELECT directory FROM session')} != {old}:
            raise ValueError('Unexpected source binding')
        conn.execute('UPDATE session SET directory=?', (str(source),))
        message_cwds = 0
        for identity, raw in conn.execute('SELECT id, data FROM message').fetchall():
            data = json.loads(raw)
            if data.get('path', {}).get('cwd') == old:
                data['path']['cwd'] = str(source)
                conn.execute('UPDATE message SET data=? WHERE id=?',
                             (json.dumps(data, separators=(',', ':')), identity))
                message_cwds += 1
        after = {name: conn.execute(f'SELECT * FROM "{name}"').fetchall() for name in tables}
        assert all(before[name] == after[name] for name in tables if name not in ('session', 'message'))
        fields = [r[1] for r in conn.execute('PRAGMA table_info(session)')]
        column = fields.index('directory')
        assert [[*r[:column], *r[column+1:]] for r in before['session']] == [
            [*r[:column], *r[column+1:]] for r in after['session']]
        fields = [r[1] for r in conn.execute('PRAGMA table_info(message)')]
        column = fields.index('data')
        for original, adapted in zip(before['message'], after['message']):
            assert original[:column]+original[column+1:] == adapted[:column]+adapted[column+1:]
            data = json.loads(adapted[column])
            if data.get('path', {}).get('cwd') == str(source):
                data['path']['cwd'] = old
            assert json.loads(original[column]) == data
    # closing() also finishes WAL checkpointing before the caller hashes the DB.
    return message_cwds


def profile(root, base_python, runtime):
    quote = lambda p: json.dumps(str(p))
    # Do not grant /System wholesale: /System/Volumes/Data aliases user files.
    reads = [root, runtime, '/System/Library', '/usr/lib', '/usr/share', '/private/var/db/timezone']
    companions = [root/'source-profile/data/opencode'/('opencode.db'+s)
                  for s in ('-wal', '-shm', '-journal')]
    return '\n'.join([
        '(version 1)', '(deny default)', '(allow file-read-metadata)',
        '(allow sysctl-read)', '(allow process-fork)',
        f'(allow process-exec (literal {quote(base_python)}))',
        '(allow file-read* '+ ' '.join(f'(subpath {quote(p)})' for p in reads)+')',
        # Reading the root directory is needed by Python startup on this Mac.
        # This literal rule does not allow reading any child file contents.
        '(allow file-read* (literal "/") (literal "/private/etc/localtime"))',
        f'(allow file-write* (subpath {quote(root/"work")}))',
        '(allow file-write* '+ ' '.join(f'(literal {quote(p)})' for p in companions)+')',
        '(allow file-read* file-write* file-ioctl (literal "/dev/null") '
        '(literal "/dev/tty") (regex #"^/dev/ttys[0-9]+$"))',
        '(allow file-read* (literal "/dev/random") (literal "/dev/urandom"))',
        '(allow signal (target self))', '(deny network*)',
        '(allow mach-lookup (global-name "com.apple.system.opendirectoryd.libinfo") '
        '(global-name "com.apple.logd") (global-name "com.apple.system.logger"))', '',
    ])


def launcher(root):
    env = {
        'HOME': root/'work/home', 'TMPDIR': root/'work/tmp',
        'PATH': '/usr/bin:/bin', 'LC_CTYPE': 'UTF-8', 'TERM': 'xterm-256color',
        'OWL_CONFIG_HOME': root/'work/config',
        'XDG_CONFIG_HOME': root/'work/home/.config',
        'XDG_CACHE_HOME': root/'work/home/.cache',
        'XDG_DATA_HOME': root/'source-profile/data',
        'CODEX_HOME': root/'work/native/codex',
        'GEMINI_CLI_HOME': root/'work/native/gemini',
        'HERMES_HOME': root/'work/native/hermes',
        'PYTHONDONTWRITEBYTECODE': '1', 'PIP_NO_INDEX': '1',
        'PIP_CONFIG_FILE': '/dev/null',
    }
    cmd = ['/usr/bin/env', '-i', *[f'{k}={v}' for k, v in env.items()],
           '/usr/bin/sandbox-exec', '-f', str(root/'sandbox.sb'),
           str(root/'app/venv/bin/python'), '-I', '-B', '-m', 'workledger.public_cli']
    return ('#!/bin/sh\nset -eu\numask 077\ncd '+shlex.quote(str(root/'work'))+'\n'
            'if [ "$#" -eq 0 ]; then\n'
            "  printf '%s\\n' 'OWL: локальная проверка без сети и моделей.' "
            "'Задание находится в файле Задание.txt рядом с этим запуском.'\nfi\n"
            'exec '+' '.join(shlex.quote(s) for s in cmd)+' "$@"\n')


def setup(root, bundle, practice):
    if sys.platform != 'darwin' or sys.version_info < (3, 11):
        raise ValueError('macOS and local Python 3.11+ required')
    if root.exists():
        raise ValueError('Use a new directory; existing practice is preserved')
    if not Path('/usr/bin/sandbox-exec').is_file():
        raise ValueError('sandbox-exec missing; refusing an unconfined launcher')
    wheel, = bundle.glob('open_work_ledger_bootstrap-*.whl')
    if (sha(wheel) != WHEEL_SHA or sha(practice) != PRACTICE_SHA
            or sha(bundle/'manifest.json') != MANIFEST_SHA):
        raise ValueError('Unexpected candidate or practice snapshot')
    manifest = json.loads((bundle/'manifest.json').read_text())
    for name, wanted in manifest['artifacts'].items():
        path = bundle/name
        if Path(name).is_absolute() or '..' in Path(name).parts or sha(path) != wanted:
            raise ValueError('Bundle checksum mismatch')
    os.umask(0o077)
    root.mkdir(mode=0o700, parents=True)
    for directory in ('work/home', 'work/tmp', 'work/native/codex',
                      'work/native/gemini', 'work/native/hermes'):
        (root/directory).mkdir(parents=True, exist_ok=True)
    with tarfile.open(practice) as archive:
        members = archive.getmembers()
        for member in members:
            path = Path(member.name)
            if member.isdir() and (member.name in ('sources', 'sources/OWL', 'source-profile',
                    'source-profile/data', 'source-profile/data/opencode') or
                    member.name.startswith('sources/OWL/')) and '..' not in path.parts:
                continue
            if (not member.isfile() or path.is_absolute() or '..' in path.parts
                    or not (member.name.startswith('sources/OWL/') or member.name ==
                            'source-profile/data/opencode/opencode.db')):
                raise ValueError('Unexpected practice member')
            target = root/path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())
    db = root/'source-profile/data/opencode/opencode.db'
    original_db_sha = sha(db)
    message_cwds = rebind_database(db, root/'sources/OWL')
    for path in (root/'sources').rglob('*'):
        path.chmod(0o555 if path.is_dir() else 0o444)
    (root/'sources').chmod(0o555)
    db.chmod(0o444)
    install_env = {
        'PATH': '/usr/bin:/bin', 'HOME': str(root/'work/home'),
        'TMPDIR': str(root/'work/tmp'), 'PIP_NO_INDEX': '1',
        'PIP_CONFIG_FILE': '/dev/null', 'PYTHONNOUSERSITE': '1',
        'OWL_PYTHON': sys.executable, 'OWL_INSTALL_ROOT': str(root/'app'),
        'OWL_BIN_DIR': str(root/'private-bin'), 'OWL_WHEEL': str(wheel),
        'OWL_WHEELHOUSE': str(bundle/'wheelhouse'),
    }
    with (root/'install.log').open('w') as log:
        subprocess.run(['/bin/sh', str(bundle/'install.sh')], env=install_env,
                       stdout=log, stderr=log, check=True, timeout=180)
    python = root/'app/venv/bin/python'
    lib = Path(subprocess.check_output([str(python), '-I', '-c',
        'import sysconfig;print(sysconfig.get_path("purelib"))'], text=True).strip())
    with zipfile.ZipFile(wheel) as archive:
        payload = [n for n in archive.namelist() if n.startswith('workledger/') and not n.endswith('/')]
        assert all((lib/n).read_bytes() == archive.read(n) for n in payload)
    runtime = Path(sys.base_prefix).resolve()
    base_python = Path(sys._base_executable).resolve()
    (root/'sandbox.sb').write_text(profile(root, base_python, runtime))
    start = root/'Запустить OWL.command'
    start.write_text(launcher(root)); start.chmod(0o700)
    (root/'Задание.txt').write_text(
        'OWL — проверка на Mac без VPS\n\n'
        'Дважды щёлкните «Запустить OWL.command». Установка уже выполнена.\n'
        'Найдите учебный проект средствами OWL, перенесите его для Gemini CLI\n'
        'и подготовьте задачу для продолжения с сохранённой историей.\n'
        'Модель не запускайте. Личные аккаунты не подключайте.\n\n'
        'Закройте OWL и запустите снова. Найдите сохранённую задачу. Затем\n'
        'используйте полученную резервную копию для подготовки задачи в новом\n'
        'месте, сохранив исходный проект и первую подготовку без изменений.\n\n'
        'В файле «Отзыв.txt» опишите, что перенеслось, какие потери вы увидели,\n'
        'где продолжать работу и где находится отчёт. При затруднении запишите\n'
        'действие, ожидание и сообщение. Подсказки по меню заранее не нужны.\n'
        'Парольную фразу сохраните у себя; не вставляйте её или историю в отзыв.\n\n'
        'Сеть и запуск внешних программ запрещены macOS sandbox. Модельная\n'
        'работа в эту проверку не входит. Используется копия учебного проекта\n'
        'и ранее записанной истории OpenCode; личные хранилища не подключены.\n'
        'Все результаты находятся внутри work этой папки. Папку не перемещайте: \n'
        'окружение привязано к её текущему пути. Для выхода используйте Ctrl+C.\n')
    # Feedback must be writable through the sandbox, with a convenient Finder link.
    feedback = root/'work/Отзыв.txt'
    feedback.write_text('Что получилось:\n\nПотери и ограничения:\n\nГде продолжать и найти отчёт:\n\nЗатруднения:\n')
    (root/'Отзыв.txt').symlink_to(feedback)
    passport = {
        'schema': 'owl-mac-owner-kit-1', 'python': platform.python_version(),
        'architecture': platform.machine(), 'product_source': manifest['source_commit'],
        'wheel_sha256': sha(wheel), 'installed_payload_files': len(payload),
        'practice_archive_sha256': sha(practice),
        'source_files': sum(m.isfile() for m in members)-1,
        'database_original_sha256': original_db_sha, 'database_copy_sha256': sha(db),
        'database_change': 'Only session.directory and message.data.path.cwd rebound in isolated copy',
        'message_cwds_rebound': message_cwds,
        'message_text_and_part_rows_unchanged': True,
        'human_usability': 'NOT_RUN', 'model_calls': 0, 'hosted_ci_started': False,
        'network_policy': 'deny network*', 'external_exec_policy': 'only base Python',
    }
    (root/'installation.json').write_text(json.dumps(passport, indent=2)+'\n')
    return passport


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--practice', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(setup(args.root.absolute(), args.bundle.resolve(), args.practice.resolve())))
