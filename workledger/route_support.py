"""Machine-readable, conservative OWL interoperability capability contract.

This matrix declares what the offline CLI actually performs. A synthetic
roundtrip is NOT a successful native agent resume, account migration, or
live provider call. Capability labels intentionally fail closed.
"""
from .vendor_requests import PROVIDERS

INPUTS = {
    'moirai-chat': 'generic-text-chat',
    'codex-jsonl': 'restricted-native-agent-export',
    'claude-code-jsonl': 'restricted-native-agent-export',
    'opencode-export': 'restricted-native-agent-export',
    'owlpack': 'portable-evidence-archive',
    **{'wire-' + p: 'provider-wire-json' for p in PROVIDERS},
}
OUTPUTS = {
    'owlpack': 'portable-owl-archive',
    'moirai-chat': 'generic-text-chat',
    **{'request-' + p: 'inert-api-request' for p in PROVIDERS},
}
REQUIREMENTS = ('offline-text', 'native-resume', 'live-provider', 'consumer-account')
SCHEMA = 'owl-route-support-1'


def assess(source, target, *, require='offline-text'):
    """Describe a pair, including hard refusals for unproven high-level claims."""
    if source not in INPUTS:
        raise ValueError('unknown source adapter')
    if target not in OUTPUTS:
        raise ValueError('unknown destination adapter')
    if require not in REQUIREMENTS:
        raise ValueError('unknown capability requirement')
    eligible = require == 'offline-text'
    target_type = OUTPUTS[target]
    return {
        'schema': SCHEMA,
        'source_adapter': source,
        'source_input_class': INPUTS[source],
        'target_adapter': target,
        'target_output_class': target_type,
        'required_capability': require,
        'can_proceed': eligible,
        'verified_level': 'synthetic-offline-text-projection',
        'verification_basis': 'synthetic-fixtures-only',
        'content_scope': 'strict-plain-text-subset',
        'source_explicit_local_file': True,
        'source_original_preserved': True,
        'target_writes_live_agent_store': False,
        'native_runtime_resume_verified': False,
        'live_provider_call_verified': False,
        'consumer_account_migration_verified': False,
        'tool_calls_replayed': False,
        'may_require_explicit_loss_consent': True,
        'target_artifact': (
            'context.owlpack' if target_type == 'portable-owl-archive'
            else 'target.json'
        ),
        'refusal_reason': (
            None if eligible else {
                'native-resume': 'no native target runtime acceptance and continuation proof',
                'live-provider': 'requests are inert files; no provider API call',
                'consumer-account': 'consumer account/project history import unsupported',
            }[require]
        ),
    }


def support_matrix():
    routes = [assess(source, target)
              for source in INPUTS for target in OUTPUTS]
    return {
        'schema': 'owl-route-support-matrix-1',
        'supported_sources': list(INPUTS),
        'supported_destinations': list(OUTPUTS),
        'declared_routes': len(routes),
        'verified_native_resumes': 0,
        'verified_live_provider_routes': 0,
        'scope': 'synthetic-offline-text-projection-only',
        'routes': routes,
    }


def require_capability(source, target, require='offline-text'):
    result = assess(source, target, require=require)
    if not result['can_proceed']:
        raise ValueError('unsupported requested capability: ' +
                         require + '; ' + result['refusal_reason'])
    return result
