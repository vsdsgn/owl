"""Bounded large visible histories; original messages survive envelope framing."""
import os
from pathlib import Path
import stat

MAX_HISTORY_BYTES = 32 * 1024 * 1024
MAX_ORIGINAL_MESSAGE = 1024 * 1024
FRAGMENT_CHARS = 100000  # Existing envelope limit remains unchanged.


def frame_message(role, text, number):
    if len(text) > MAX_ORIGINAL_MESSAGE:
        raise ValueError('visible message exceeds bounded 1Mi character limit')
    if len(text) <= FRAGMENT_CHARS:
        return [{'role':role, 'content':text}]
    parts = (len(text)+FRAGMENT_CHARS-1)//FRAGMENT_CHARS
    return [{'role':role,'content':text[i*FRAGMENT_CHARS:(i+1)*FRAGMENT_CHARS],
             'extensions':{'owl_fragment':{'message':number,'part':i,'parts':parts}}}
            for i in range(parts)]


def original_messages(envelope):
    """Reject missing/reordered/mixed fragments; no summarization or truncation."""
    messages = envelope['messages']; result = []; offset = 0
    while offset < len(messages):
        message = messages[offset]
        if not message.get('extensions'):
            result.append({'role':message['role'],'content':message['content']})
            offset += 1; continue
        extension = message['extensions']
        if set(extension) != {'owl_fragment'}:
            raise ValueError('unsupported projected message extension')
        fragment = extension['owl_fragment']
        if (not isinstance(fragment,dict) or set(fragment) != {'message','part','parts'} or
                any(type(fragment[k]) is not int for k in fragment) or
                fragment['message'] != len(result) or fragment['part'] != 0 or
                not 2 <= fragment['parts'] <= 11):
            raise ValueError('invalid history fragment sequence')
        count = fragment['parts']; group = messages[offset:offset+count]
        if len(group) != count: raise ValueError('missing history fragments')
        for i, part in enumerate(group):
            if (part['role'] != message['role'] or part.get('extensions') != {
                    'owl_fragment':{'message':len(result),'part':i,'parts':count}} or
                    not 1 <= len(part['content']) <= FRAGMENT_CHARS or
                    (i < count-1 and len(part['content']) != FRAGMENT_CHARS)):
                raise ValueError('changed or reordered history fragment')
        text = ''.join(part['content'] for part in group)
        if len(text) > MAX_ORIGINAL_MESSAGE: raise ValueError('history message exceeds bound')
        result.append({'role':message['role'],'content':text}); offset += count
    return result


def read_generated_history(path):
    """Only for archive-derived history; ordinary project files retain 4MiB cap."""
    path = Path(path)
    fd = os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_HISTORY_BYTES:
            raise ValueError('unsafe or oversized generated history')
        with os.fdopen(fd,'rb',closefd=False) as f: data = f.read(MAX_HISTORY_BYTES+1)
        if len(data) > MAX_HISTORY_BYTES: raise ValueError('generated history exceeds bound')
        return data
    finally: os.close(fd)
