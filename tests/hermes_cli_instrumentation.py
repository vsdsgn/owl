"""Optional QA instrumentation for the genuine Hermes CLI; does not replace its entrypoint."""
import json
import os
from pathlib import Path
from hermes_history_runner import allowed_path


def install():
    workspace = Path(os.environ['OWL_HERMES_QA_WORKSPACE']).resolve()
    events = Path(os.environ['OWL_HERMES_QA_EVENTS'])
    # The CLI's custom provider uses standard OpenAI-compatible env names.
    os.environ['GOOGLEAPIS_API_KEY'] = os.environ['GEMINI_API_KEY']
    os.environ['CUSTOM_BASE_URL'] = 'https://generativelanguage.googleapis.com/v1beta/openai/'
    import model_tools
    original = model_tools.handle_function_call
    definitions = model_tools.get_tool_definitions

    def emit(event):
        with events.open('a', encoding='utf-8') as f:
            f.write(json.dumps(event) + '\n')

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

    def file_definitions(*args, **kwargs):
        return [t for t in definitions(*args, **kwargs)
                if t['function']['name'] in ('read_file', 'write_file')]

    model_tools.handle_function_call = guarded
    model_tools.get_tool_definitions = file_definitions
    emit({'type': 'cli_instrumentation', 'file_gate_installed': True})


def verify_resume(db_path, session_id, marker, stdout, events):
    """Require native persisted recall, not a printed prompt or a new session."""
    import sqlite3
    with sqlite3.connect('file:' + str(db_path) + '?mode=ro', uri=True) as db:
        if db.execute('SELECT id FROM sessions').fetchall() != [(session_id,)]:
            raise ValueError('CLI resume created another session')
        row = db.execute("SELECT content FROM messages WHERE session_id=? AND role='assistant' ORDER BY id DESC LIMIT 1",
                         (session_id,)).fetchone()
    if not row or marker not in row[0] or marker not in stdout:
        raise ValueError('CLI resume did not recall the prior request')
    if any(e.get('type') == 'tool_result' for e in events):
        raise ValueError('CLI recall unexpectedly used tools')
