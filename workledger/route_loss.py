"""Risk-based metadata/goal loss policy for offline OWL source->target routes.

No private content is copied into loss summaries. These are capability- and
format-level warnings, NOT claims that all original proprietary state is
available. Explicit opt-in cannot turn an unsupported semantic into a valid
native agent conversion or authorize replay.
"""

ALLOWED = ('source-metadata', 'source-controls', 'source-model', 'target-goal')


def classify(source_kind, source_report, target_kind, target_report):
    """Sorted capability gaps that require explicit data-loss acknowledgement."""
    gaps = set()
    if source_kind == 'moirai-chat':
        if source_report.get('source_model_preserved_in_owl') is False:
            gaps.add('source-model')
    elif source_kind in ('codex-jsonl', 'claude-code-jsonl'):
        if source_report.get('full_session_lossless') is False:
            gaps.add('source-metadata')
    elif source_kind == 'opencode-export':
        if source_report.get('session_metadata_not_ported') is True or (
                source_report.get('message_metadata_not_ported') is True):
            gaps.add('source-metadata')
    elif source_kind.startswith('wire-'):
        if source_report.get('unpreserved_control_fields'):
            gaps.add('source-controls')
    if target_kind == 'moirai-chat' and target_report.get('goal_not_transferred') is True:
        gaps.add('target-goal')
    return sorted(gaps)


def negotiate(source_kind, source_report, target_kind, target_report, allowed):
    """Reject unacknowledged representational losses before publishing files."""
    if not isinstance(allowed, (list, tuple, frozenset, set)) or any(
            not isinstance(value, str) or value not in ALLOWED for value in allowed):
        raise ValueError('invalid loss allowance')
    granted = sorted(set(allowed))
    necessary = classify(source_kind, source_report, target_kind, target_report)
    missing = sorted(set(necessary) - set(granted))
    if missing:
        raise ValueError('loss acknowledgment required: ' + ', '.join(missing))
    return {
        'schema': 'owl-route-loss-policy-1',
        'required_acknowledgements': necessary,
        'allowed_acknowledgements': granted,
        'unacknowledged_losses': [],
        'source_bytes_embedded': True,
        'native_resume_proven': False,
        'automatic_tool_execution': False,
    }
