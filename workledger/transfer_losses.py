"""Bounded operator summaries from verified archive metadata; no source scans."""


def summarize(verified):
    return {
        'schema': 'owl-transfer-loss-summary-1',
        'scope': 'recorded_at_export_not_source_rescan',
        'excluded_project_entries': dict(verified['project_excluded_counts']),
        'history_redactions': verified['redaction_count'],
        'omitted_history_records_or_blocks': verified['omitted_records_or_blocks'],
        'unexported_compressed_codex_sessions': verified['unexported_compressed_codex_sessions'],
        'unexported_other_sessions': verified['unexported_other_sessions'],
        'complete_loss_inventory': False,
    }


def lines(summary):
    excluded = summary['excluded_project_entries']
    return [
        'Recorded omissions and limits (at export time; no source rescan):',
        '  Unsupported/private/ignored project entries: ' + str(excluded['unsupported_or_ignored']),
        '  Linked or special project entries: ' + str(excluded['symlink_or_special']),
        '  History redactions: ' + str(summary['history_redactions']),
        '  Omitted history records or blocks: ' + str(summary['omitted_history_records_or_blocks']),
        '  Unexported compressed Codex sessions: ' + str(summary['unexported_compressed_codex_sessions']),
        '  Other unexported sessions: ' + str(summary['unexported_other_sessions']),
        '  An excluded folder counts once; its contents were not counted.',
        '  These recorded counts are not a complete loss inventory; zero does not mean lossless.',
        '  Original omissions and lost passphrases cannot be recovered.',
        '  Native session IDs, credentials, tool/MCP state and active automations are not restored.',
        '  Visible history is reference data for a fresh session; historical permissions are not replayed.',
    ]


def recovery_report(target, workspace, summary):
    return '\n'.join([
        'OWL backup recovery report', '',
        'Verified recovered task for: ' + target,
        'Task workspace (agent edits appear here): ' + str(workspace), '',
        *lines(summary), '',
        'The encrypted input is unchanged. Recovered archive and workspace are private plaintext.',
        'Integrity verification does not prove completion of the task. No model call was started.',
        'To inspect later, choose 7. Run prepared task and enter the recovery folder.',
        'Model calls and edits require fresh approval.', '',
    ])
