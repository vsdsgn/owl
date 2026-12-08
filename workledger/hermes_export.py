"""Hermes v0.21.6 staging session -> OWL *text-only* projection.

This is NOT a full Hermes session export: messages with tool calls, reasoning,
multimodal content, compaction, archived rewinds, or tool effects fail closed.
Metadata such as timestamps, provider IDs and token accounting is not exported,
and that loss is disclosed explicitly. The goal comes from the trusted OWL
import plan; it cannot be reconstructed from a Hermes transcript alone.
"""
from pathlib import Path

from .envelope import validate_envelope
from .hermes_bridge import MAX_IMPORT_BYTES, MAX_MESSAGES, MAX_TEXT_BYTES
from .portable import canonical, digest

UNSUPPORTED = (
    "tool_calls", "tool_call_id", "tool_name", "tool_call_uid",
    "tool_call_uids", "reasoning", "reasoning_content", "reasoning_details",
    "codex_reasoning_items", "codex_message_items", "api_content",
    "absorbed_message_uids", "effect_disposition",
    "_compressed_summary", "display_metadata",
)


def _has_semantic_content(value):
    if value is None or value is False or value == "" or value == [] or value == {}:
        return False
    # Boolean true, numeric values and nonempty structured fields are never
    # silently discarded.
    return True


def export_hermes_text_projection(db, plan, session_id):
    """Return a validated OWL envelope and an explicit lossiness receipt.

    The caller must already own and have authorized a disposable Hermes
    staging SessionDB; this function makes no writes.
    """
    if not isinstance(plan, dict) or plan.get("contract") != "owl-hermes-foreign-history-1":
        raise ValueError("a verified OWL Hermes import plan is required")
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("invalid Hermes session identifier")
    db_path = getattr(db, "db_path", None)
    if db_path is None or Path(db_path).resolve().name != "state.db" or (
        Path(db_path).resolve().parent.name != "owl-hermes-staging"
    ):
        raise PermissionError("Hermes exporter restricted to isolated staging DB")
    if not hasattr(db, "get_session") or not hasattr(db, "get_messages") or (
        not hasattr(db, "find_foreign_import")
    ):
        raise TypeError("Hermes SessionDB read APIs required")
    imported_id = db.find_foreign_import(plan["origin"])
    if imported_id != session_id:
        raise ValueError("Hermes session was not imported from this OWL plan")
    meta = db.get_session(session_id)
    if not isinstance(meta, dict) or meta.get("source") != "owl":
        raise ValueError("Hermes session source is not an OWL import")
    if meta.get("parent_session_id"):
        raise ValueError("Hermes compressed or branched lineage unsupported")
    rows = db.get_messages(session_id, include_inactive=True)
    if not isinstance(rows, list) or not rows or len(rows) > MAX_MESSAGES:
        raise ValueError("invalid Hermes session length")
    messages = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid Hermes message row")
        if row.get("active") in (0, False) or row.get("compacted") not in (None, 0, False):
            raise ValueError("archived or compacted Hermes turns require separate adapter")
        for field in UNSUPPORTED:
            if _has_semantic_content(row.get(field)):
                raise ValueError("unsupported Hermes semantic message field: " + field)
        role = row.get("role")
        content = row.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str) or (
            not content.strip() or len(content.encode("utf-8")) > MAX_TEXT_BYTES
        ):
            raise ValueError("non-text or unsupported Hermes message")
        messages.append({"role": role, "content": content})
    if len(canonical(messages)) > MAX_IMPORT_BYTES:
        raise ValueError("Hermes text projection exceeds OWL budget")
    envelope = {
        "schema": "owl-context-envelope-1",
        "goal": plan["goal"], "source": "hermes-staging",
        "messages": messages, "tool_events": [], "attachments": [],
    }
    validate_envelope(envelope)
    return {
        "envelope": envelope,
        "receipt": {
            "projection": "hermes-text-only-lossy-metadata",
            "source_envelope_sha256": plan["source_envelope_sha256"],
            "hermes_session_id": session_id,
            "messages": len(messages),
            "projected_envelope_sha256": digest(canonical(envelope)),
            "metadata_not_ported": [
                "timestamps", "model_and_provider_configuration",
                "token_usage", "message_ids", "session_activity",
            ],
            "tool_replay_permitted": False,
            "network_permitted": False,
        },
    }
