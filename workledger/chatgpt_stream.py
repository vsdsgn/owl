"""Bounded, offline streaming reader for a top-level JSON array of conversations.

The input size is not capped at 32 MiB; only one individual JSON object is
retained at a time. Never extracts ZIPs, opens URLs, or invokes providers.
"""
import json
from pathlib import Path
from .portable import _unique_pairs, _invalid_constant

MAX_CONVERSATION_CHARS = 64 * 1024 * 1024
CHUNK_CHARS = 65536


def iter_conversations(path, *, chunk_chars=CHUNK_CHARS):
    """Yield records after complete JSON validation, without loading the array."""
    if not isinstance(chunk_chars, int) or chunk_chars < 1:
        raise ValueError('invalid chunk size')
    stage, depth, quoted, escaped = 'start', 0, False, False
    parts, size = [], 0
    with Path(path).open('r', encoding='utf-8-sig') as stream:
        while True:
            chunk = stream.read(chunk_chars)
            if not chunk:
                break
            start_part = 0 if stage == "value" else None
            for position, char in enumerate(chunk):
                if stage == 'value':
                    if quoted:
                        if escaped:
                            escaped = False
                        elif char == '\\':
                            escaped = True
                        elif char == '"':
                            quoted = False
                    elif char == '"':
                        quoted = True
                    elif char in '[{':
                        depth += 1
                    elif char in ']}':
                        depth -= 1
                        if depth < 0:
                            raise ValueError('unbalanced JSON record')
                        if depth == 0:
                            fragment = chunk[start_part:position + 1]
                            size += len(fragment)
                            if size > MAX_CONVERSATION_CHARS:
                                raise ValueError('individual conversation exceeds 64 MiB character limit')
                            parts.append(fragment)
                            raw = ''.join(parts)
                            value = json.loads(raw, object_pairs_hook=_unique_pairs,
                                               parse_constant=_invalid_constant)
                            if not isinstance(value, dict):
                                raise ValueError('invalid conversation object')
                            yield value
                            parts, size, start_part = [], 0, None
                            stage = 'separator'
                    continue
                if stage == 'start':
                    if char.isspace():
                        continue
                    if char != '[':
                        raise ValueError('expected JSON conversation array')
                    stage = 'item_or_end'
                elif stage in ('item_or_end', 'after_comma'):
                    if char.isspace():
                        continue
                    if char == ']' and stage == 'item_or_end':
                        stage = 'done'
                    elif char == '{':
                        stage, depth, quoted, escaped = 'value', 1, False, False
                        start_part = position
                    else:
                        raise ValueError('expected conversation object')
                elif stage == 'separator':
                    if char.isspace():
                        continue
                    if char == ',':
                        stage = 'after_comma'
                    elif char == ']':
                        stage = 'done'
                    else:
                        raise ValueError('expected comma or array close')
                else:
                    if not char.isspace():
                        raise ValueError('unexpected data after conversation array')
            if stage == 'value' and start_part is not None:
                fragment = chunk[start_part:]
                size += len(fragment)
                if size > MAX_CONVERSATION_CHARS:
                    raise ValueError('individual conversation exceeds 64 MiB character limit')
                parts.append(fragment)
    if stage != 'done':
        raise ValueError('incomplete ChatGPT conversation array')
