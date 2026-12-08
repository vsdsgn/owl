"""Offline OWL handoff compatibility preflight; metadata only, no inference."""
import argparse
import json
from .assets import unpack_bundle
from .vendor_requests import build_request

PROVIDERS = ('openai', 'openrouter', 'anthropic', 'gemini')

def inspect_compatibility(path):
    envelope, assets, manifest = unpack_bundle(path)
    if len(assets) != len(envelope['attachments']):
        raise ValueError('inconsistent bundle')
    results = {}
    for provider in PROVIDERS:
        try:
            request = build_request(envelope, provider, 'offline-fixture')
        except ValueError:
            results[provider] = {'text_request_supported': False, 'reason': 'unsupported_source_structure'}
        else:
            if request['network_permitted'] or request['tool_replay_permitted']:
                raise ValueError('unsafe request flags')
            results[provider] = {'text_request_supported': True, 'reason': 'text_request_only'}
    return {
        'schema': 'owl-offline-compatibility-1',
        'context_sha256': manifest['context']['sha256'],
        'message_count': len(envelope['messages']),
        'tool_event_count': len(envelope['tool_events']),
        'attachment_count': len(envelope['attachments']),
        'providers': results,
        'native_account_transfer_supported': False,
        'memory_transfer_supported': False,
        'model_inference_performed': False,
        'network_permitted': False,
        'tool_replay_permitted': False,
        'release_ready': False,
    }

def main():
    parser = argparse.ArgumentParser(prog='owl-compat', description='Offline OWL bundle compatibility report; no API calls')
    parser.add_argument('archive', help='local OWL v2 .owlpack archive')
    args = parser.parse_args()
    print(json.dumps(inspect_compatibility(args.archive), ensure_ascii=False, sort_keys=True))

if __name__ == '__main__':
    main()
