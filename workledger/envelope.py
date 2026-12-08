"""Vendor-neutral OWL context envelope: preserve opaque evidence, never replay."""
import re
from .portable import canonical, pack, unpack

SCHEMA = "owl-context-envelope-1"
ROLES = {"system", "developer", "user", "assistant", "tool"}
TOOL_STATES = {"requested", "completed", "failed"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

def _nonempty(value, maximum):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum

def validate_envelope(record):
    if not isinstance(record, dict) or set(record) != {"schema", "goal", "source", "messages", "tool_events", "attachments"}:
        raise ValueError("invalid envelope structure")
    if record["schema"] != SCHEMA or not _nonempty(record["goal"], 10000) or not _nonempty(record["source"], 128):
        raise ValueError("invalid envelope header")
    messages = record["messages"]
    events = record["tool_events"]
    attachments = record["attachments"]
    if not isinstance(messages, list) or len(messages) > 10000 or not isinstance(events, list) or len(events) > 1000 or not isinstance(attachments, list) or len(attachments) > 1000:
        raise ValueError("envelope sections oversized")
    for message in messages:
        if not isinstance(message, dict) or not {"role", "content"} <= set(message) or set(message) - {"role", "content", "extensions"}:
            raise ValueError("invalid message fields")
        if not isinstance(message["role"], str) or message["role"] not in ROLES or not isinstance(message["content"], str) or len(message["content"]) > 100000:
            raise ValueError("invalid message")
        if "extensions" in message and not isinstance(message["extensions"], dict):
            raise ValueError("extensions must be a JSON object")
    ids = set()
    for event in events:
        if not isinstance(event, dict) or set(event) != {"call_id", "tool_name", "status", "payload"}:
            raise ValueError("invalid tool event structure")
        eid = event["call_id"]
        if not _nonempty(eid, 128) or eid in ids or not _nonempty(event["tool_name"], 128) or not isinstance(event["status"], str) or event["status"] not in TOOL_STATES or not isinstance(event["payload"], dict):
            raise ValueError("invalid tool event")
        ids.add(eid)
    for item in attachments:
        if not isinstance(item, dict) or set(item) != {"uri", "sha256", "media_type"}:
            raise ValueError("invalid attachment reference")
        if not _nonempty(item["uri"], 2000) or not _nonempty(item["media_type"], 128) or not isinstance(item["sha256"], str) or not SHA256_RE.fullmatch(item["sha256"]):
            raise ValueError("invalid attachment digest or URI")
    # Force valid, finite, JSON-only contents for opaque extension payloads.
    canonical(record)
    return record

def export_envelope(goal, source, destination, *, messages=None, tool_events=None, attachments=None):
    record = {"schema": SCHEMA, "goal": goal, "source": source, "messages": messages or [], "tool_events": tool_events or [], "attachments": attachments or []}
    validate_envelope(record)
    pack(record, destination)
    return record

def restore_envelope(path):
    record, manifest = unpack(path)
    validate_envelope(record)
    return {"envelope": record, "sha256": manifest["sha256"], "tool_replay_permitted": False}
