"""Real installed Hermes engine with a QA-only, fail-closed file dispatch gate."""
import contextlib
import json
import os
from pathlib import Path
import sys

READABLE = {'AGENTS.md', 'CLAUDE.md', 'TASKS.md', 'tickets.py',
            'OWL_PROJECT_HISTORY.json', 'OWL_EXPORT_MANIFEST.json', 'OWL_IMPORT_RECEIPT.json'}


def allowed_path(workspace, name, args):
    if name not in ('read_file', 'write_file') or not isinstance(args, dict):
        raise ValueError('tool not authorized')
    value = args.get('path')
    if not isinstance(value, str) or not value:
        raise ValueError('explicit file path required')
    path = Path(value)
    if not path.is_absolute():
        path = workspace / path
    if path.is_symlink() or path.parent.resolve() != workspace.resolve():
        raise ValueError('file outside isolated project')
    allowed = READABLE if name == 'read_file' else {'tickets.py'}
    if path.name not in allowed or not path.is_file():
        raise ValueError('file not authorized')
    return path.resolve()


def emit(value):
    sys.__stdout__.write(json.dumps(value) + '\n')
    sys.__stdout__.flush()


def main():
    source, workspace, prompt = Path(sys.argv[1]), Path.cwd(), sys.argv[2]
    sys.path.insert(0, str(source))
    with contextlib.redirect_stdout(sys.stderr):
        import model_tools
        from run_agent import AIAgent
        from hermes_state import SessionDB
        original = model_tools.handle_function_call
        def guarded(name, args, *rest, **kw):
            try:
                path = allowed_path(workspace, name, args)
            except ValueError:
                emit({'type': 'tool_result', 'tool_name': name, 'status': 'denied'})
                return json.dumps({'error': 'QA file policy denied this call'})
            result = original(name, {**args, 'path': str(path)}, *rest, **kw)
            try:
                parsed = json.loads(result) if isinstance(result, str) else result
                success = isinstance(parsed, dict) and not parsed.get('error')
            except ValueError:
                success = False
            emit({'type': 'tool_result', 'tool_name': name, 'path': str(path),
                  'status': 'success' if success else 'error'})
            return result
        model_tools.handle_function_call = guarded
        db = SessionDB(db_path=Path(os.environ['HERMES_HOME']) / 'state.db')
        agent = AIAgent(provider='custom', api_mode='chat_completions',
            base_url='https://generativelanguage.googleapis.com/v1beta/openai/',
            api_key=os.environ['GEMINI_API_KEY'], model=os.environ['OWL_HERMES_MODEL'],
            session_db=db, session_id='owl-hermes-history-fixture', platform='cli',
            enabled_toolsets=['file'], quiet_mode=True, skip_context_files=True,
            skip_memory=True, skip_background_review=True, max_iterations=8,
            max_tokens=1500, run_budget_seconds=150)
        agent.tools = [t for t in agent.tools if t['function']['name'] in ('read_file','write_file')]
        agent.valid_tool_names = {'read_file','write_file'}
        agent._api_max_retries = 1
        try:
            result = agent.run_conversation(prompt, task_id='owl-history-qa')
            stored = db.get_messages_as_conversation('owl-hermes-history-fixture')
            success = bool(result.get('final_response')) and bool(stored)
            emit({'type': 'result', 'status': 'success' if success else 'error',
                  'session_persisted': bool(stored), 'runtime': str(source),
                  'native_session_resumed': False})
        finally:
            agent.close()
            db.close()


if __name__ == '__main__':
    main()
