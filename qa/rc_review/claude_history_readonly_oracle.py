"""Offline, independent evidence checker; never invokes a client or imports OWL."""
import json
from pathlib import Path
import re


def verify(events, context, workspace, expected, prompt, before, after):
    assert before and before == after, 'workspace changed or no fingerprints'
    workspace = Path(workspace).resolve()
    initial = [e for e in events if e.get('type') == 'system' and e.get('subtype') == 'init']
    assert len(initial) == 1 and initial[0].get('apiKeySource') == 'none', 'API key route or missing init'
    assert set(initial[0]['tools']) == {'Read', 'Glob', 'Grep'}, 'unexpected tools'
    final = [e for e in events if e.get('type') == 'result']
    assert len(final) == 1 and final[0].get('subtype') == 'success' and not final[0].get('is_error'), 'native failure'
    answers = json.loads(final[0]['result'])['answers']
    assert len(answers) == len(expected), 'missing or extra answers'
    assert len({a['topic'] for a in answers}) == len(answers), 'duplicate answer topic'
    calls, returned = {}, {}
    allowed = {'OWL_HANDOFF_INDEX.json', 'OWL_HANDOFF_TASK.json', 'OWL_HANDOFF_HISTORY.md'}
    for event in events:
        for block in event.get('message', {}).get('content', []):
            if block.get('type') == 'tool_use':
                name, data = block['name'], block['input']
                assert name in {'Read', 'Grep'}, 'unexpected tool execution'
                path = Path(data.get('file_path', data.get('path', ''))).resolve()
                assert path.parent == workspace and path.name in allowed, 'read outside challenge files'
                calls[block['id']] = (name, path.name)
            elif block.get('type') == 'tool_result':
                assert not block.get('is_error'), 'tool error'
                returned[block['tool_use_id']] = block['content']
    assert calls and all(k in returned for k in calls), 'incomplete trace'
    assert next(iter(calls.values())) == ('Read', 'OWL_HANDOFF_INDEX.json'), 'index not read first'
    texts = []
    for key, (name, path) in calls.items():
        if name != 'Read' or path != 'OWL_HANDOFF_HISTORY.md':
            continue
        raw = returned[key]
        decoded = ''
        for line in raw.splitlines():
            match = re.match(r'^\s*\d+\t(.*)$', line)
            fragment = match[1] if match else line
            if fragment.startswith('"'):
                decoded += json.loads(fragment)
        texts.append((raw, decoded))
    sessions = {s['portable_session_id']: s['messages'] for s in context['history']}
    for answer in answers:
        ref = expected[answer['topic']]
        assert (answer['session'], answer['message']) == ref, 'wrong citation'
        message = sessions[ref[0]][ref[1]-1]
        assert message['role'] == 'user', 'not an owner message'
        body = message['content'].strip().removeprefix('<send_user_message_question_reply>').removesuffix('</send_user_message_question_reply>').strip()
        original_answer = json.loads(body)[0]['answer']
        assert answer['quote'] == original_answer and original_answer not in prompt, 'wrong quote or leaked answer'
        assert any(f'Message {ref[1]}: user' in raw and original_answer in decoded for raw, decoded in texts), 'no successful history read containing answer'
    return {'status': 'PASS', 'exact_source_citations': len(answers), 'tool_calls': len(calls),
            'history_range_reads': sum(n == 'Read' and p == 'OWL_HANDOFF_HISTORY.md' for n,p in calls.values()),
            'workspace_unchanged': True, 'native_turns': final[0]['num_turns']}
