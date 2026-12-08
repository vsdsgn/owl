"""Strict, offline provider-message -> vendor-neutral OWL envelope import.

These are public *wire message shapes*, not consumer chat exports or private
provider account/session state. Unsupported semantics must fail closed.
"""
from .envelope import validate_envelope
from .portable import canonical, digest

PROVIDERS = ('openai', 'openrouter', 'anthropic', 'gemini')
SCHEMA = 'owl-provider-wire-import-1'
MAX_TEXT = 100000
MAX_TURNS = 10000


def capabilities():
    return {
        'schema': 'owl-provider-wire-capabilities-1',
        'adapters': [
            {'provider': p, 'inbound': 'text-only provider message JSON',
             'outbound': 'offline request JSON', 'consumer_account_export': False,
             'tool_execution': False, 'memory_migration': False}
            for p in PROVIDERS
        ],
        'network_permitted': False,
        'production_agent_modification': False,
    }


def _keys(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= set(obj) or set(obj) - (set(required) | set(optional)):
        raise ValueError('unsupported or missing wire-format fields')


def _plain_text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
        raise ValueError('empty or oversized wire text')
    return value


def _one_text_part(parts, *, kind):
    if not isinstance(parts, list) or len(parts) != 1:
        raise ValueError('non-single text parts require explicit lossless adapter')
    part = parts[0]
    if kind == 'anthropic':
        _keys(part, ('type', 'text'))
        if part['type'] != 'text':
            raise ValueError('unsupported Anthropic content block')
    else:
        _keys(part, ('text',))
    return _plain_text(part['text'])


def _openai(record):
    controls = ('model', 'max_completion_tokens', 'max_tokens', 'temperature', 'stream')
    if isinstance(record, list):
        source = record
        skipped = []
    else:
        _keys(record, ('messages',), controls)
        source = record['messages']
        skipped = sorted(k for k in record if k != 'messages')
    if not isinstance(source, list) or not source or len(source) > MAX_TURNS:
        raise ValueError('invalid wire messages')
    result = []
    for m in source:
        _keys(m, ('role', 'content'))
        if m['role'] not in ('system', 'developer', 'user', 'assistant'):
            raise ValueError('unsupported role or tool message')
        result.append({'role': m['role'], 'content': _plain_text(m['content'])})
    return result, skipped


def _anthropic(record):
    controls = ('model', 'max_tokens', 'temperature', 'stream')
    _keys(record, ('messages',), ('system',) + controls)
    skipped = sorted(k for k in record if k not in ('messages', 'system'))
    turns = []
    if 'system' in record:
        system = record['system']
        if isinstance(system, str):
            text = _plain_text(system)
        else:
            text = _one_text_part(system, kind='anthropic')
        turns.append({'role': 'system', 'content': text})
    messages = record['messages']
    if not isinstance(messages, list) or not messages or len(messages) > MAX_TURNS:
        raise ValueError('invalid Anthropic message list')
    for m in messages:
        _keys(m, ('role', 'content'))
        if m['role'] not in ('user', 'assistant'):
            raise ValueError('unsupported Anthropic role')
        content = m['content']
        text = _plain_text(content) if isinstance(content, str) else _one_text_part(content, kind='anthropic')
        turns.append({'role': m['role'], 'content': text})
    return turns, skipped


def _gemini(record):
    controls = ('model', 'generationConfig')
    _keys(record, ('contents',), ('systemInstruction',) + controls)
    skipped = sorted(k for k in record if k not in ('contents', 'systemInstruction'))
    turns = []
    if 'systemInstruction' in record:
        system = record['systemInstruction']
        _keys(system, ('parts',))
        turns.append({'role': 'system',
                      'content': _one_text_part(system['parts'], kind='gemini')})
    contents = record['contents']
    if not isinstance(contents, list) or not contents or len(contents) > MAX_TURNS:
        raise ValueError('invalid Gemini content list')
    for c in contents:
        _keys(c, ('role', 'parts'))
        if c['role'] not in ('user', 'model'):
            raise ValueError('unsupported Gemini role')
        turns.append({'role': 'assistant' if c['role'] == 'model' else 'user',
                      'content': _one_text_part(c['parts'], kind='gemini')})
    return turns, skipped


def import_wire(provider, record, goal):
    """Return exact text context and metadata-only loss disclosure."""
    if provider not in PROVIDERS:
        raise ValueError('unsupported provider')
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 10000:
        raise ValueError('invalid goal')
    canonical(record)  # strict JSON types, duplicate-key rejection is at decode
    if provider in ('openai', 'openrouter'):
        messages, omitted = _openai(record)
    elif provider == 'anthropic':
        messages, omitted = _anthropic(record)
    else:
        messages, omitted = _gemini(record)
    envelope = {
        'schema': 'owl-context-envelope-1', 'goal': goal,
        'source': provider + '-wire-messages',
        'messages': messages, 'tool_events': [], 'attachments': [],
    }
    validate_envelope(envelope)
    report = {
        'schema': SCHEMA, 'source_provider': provider,
        'source_kind': 'provider-message-wire-shape',
        'message_count': len(messages),
        'unpreserved_control_fields': omitted,
        'message_text_preserved': True,
        'system_and_role_semantics_preserved': True,
        'consumer_account_migration': False,
        'native_memory_migration': False,
        'tool_execution_permitted': False,
        'network_permitted': False,
        'source_sha256': digest(canonical(record)),
        'not_claimed': [
            'native chat export compatibility',
            'tool or multimodal portability',
            'provider-side session state and memory',
            'provenance authenticity',
        ],
    }
    return envelope, report
