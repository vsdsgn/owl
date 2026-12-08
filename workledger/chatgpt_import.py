"""Conservative ChatGPT conversations.json importer and privacy-safe loss audit.

Only the explicit current-node ancestry path is imported. All skipped data is
counted; unsupported content on that path fails closed. Nothing is transmitted.
"""
from .envelope import SCHEMA, validate_envelope

ROLES = {"system", "developer", "user", "assistant"}
REPORT_SCHEMA = "owl-chatgpt-import-audit-1"


def _text(message):
    if not isinstance(message, dict) or not isinstance(message.get("author"), dict):
        raise ValueError("invalid ChatGPT message")
    role = message["author"].get("role")
    if role not in ROLES:
        raise ValueError("unsupported ChatGPT role")
    # Internal/tool-directed turns cannot be represented as public chat text.
    if (message.get("recipient") not in (None, "all") or
            message["author"].get("recipient") not in (None, "all") or
            message["author"].get("name") not in (None, "") or
            message.get("to") not in (None, "all")):
        raise ValueError("tool-directed ChatGPT message")
    if message.get("channel") not in (None, "final"):
        raise ValueError("non-final ChatGPT channel")
    metadata = message.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("invalid ChatGPT metadata")
    if metadata.get("is_visually_hidden_from_conversation") not in (None, False):
        raise ValueError("hidden ChatGPT message")
    if metadata.get("channel") not in (None, "final"):
        raise ValueError("non-final ChatGPT metadata channel")
    # A partial streamed assistant reply is not a completed conversation
    # turn. Older exports may omit these optional completion indicators.
    if role == "assistant":
        if message.get("status") not in (None, "finished_successfully", "completed"):
            raise ValueError("unfinished ChatGPT assistant status")
        if message.get("end_turn") not in (None, True) or (
                "end_turn" in message and type(message["end_turn"]) is not bool
                and message["end_turn"] is not None):
            raise ValueError("unfinished ChatGPT assistant turn")
    content = message.get("content")
    if not isinstance(content, dict) or content.get("content_type") != "text":
        raise ValueError("unsupported ChatGPT content type")
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts or any(not isinstance(p, str) for p in parts):
        raise ValueError("unsupported non-text ChatGPT parts")
    value = "\n".join(parts)
    if not value.strip():
        raise ValueError("empty ChatGPT turn")
    if len(value) > 100000:
        raise ValueError("ChatGPT turn exceeds OWL text limit")
    return {"role": role, "content": value}


def _id(conversation):
    # Official exports may use conversation_id instead of the legacy id.
    if not isinstance(conversation, dict):
        raise ValueError("invalid ChatGPT conversation")
    first, second = conversation.get("conversation_id"), conversation.get("id")
    supplied = [x for x in (first, second) if x is not None]
    if (not supplied or any(not isinstance(x, str) or not x for x in supplied)
            or len(set(supplied)) != 1):
        raise ValueError("invalid or conflicting ChatGPT conversation ID")
    return supplied[0]


def _select(conversations, conversation_id):
    if not isinstance(conversations, list) or not isinstance(conversation_id, str) or not conversation_id:
        raise ValueError("invalid ChatGPT export or conversation ID")
    matches = [c for c in conversations if isinstance(c, dict) and (
        c.get("id") == conversation_id or
        c.get("conversation_id") == conversation_id)]
    if len(matches) != 1:
        raise ValueError("conversation ID not found or ambiguous")
    conversation = matches[0]
    if _id(conversation) != conversation_id:
        raise ValueError("conflicting ChatGPT conversation identifiers")
    mapping, node = conversation.get("mapping"), conversation.get("current_node")
    if not isinstance(mapping, dict) or not isinstance(node, str) or node not in mapping:
        raise ValueError("missing selected conversation branch")
    chain, visited = [], set()
    while node is not None:
        if node in visited or len(visited) >= 10000:
            raise ValueError("cyclic or oversized conversation")
        visited.add(node)
        entry = mapping.get(node)
        if not isinstance(entry, dict):
            raise ValueError("missing ancestor node")
        if "parent" not in entry or "message" not in entry:
            raise ValueError("incomplete ChatGPT selected node")
        chain.append(entry)
        node = entry["parent"]
        if node is not None and not isinstance(node, str):
            raise ValueError("invalid parent reference")
    return conversation, mapping, list(reversed(chain)), visited


def audit_conversation(conversations, conversation_id):
    """Metadata-only report: never echoes message text, titles, IDs or payloads."""
    conversation, mapping, chain, visited = _select(conversations, conversation_id)
    messages = [entry["message"] for entry in chain if entry.get("message") is not None]
    message_keys, author_keys, content_keys = set(), set(), set()
    rejected = 0
    oversized = 0
    for message in messages:
        try:
            _text(message)
        except ValueError as exc:
            rejected += 1
            if "ChatGPT turn exceeds OWL text limit" in str(exc):
                oversized += 1
        if isinstance(message, dict):
            message_keys.update(set(message) - {"author", "content"})
            if isinstance(message.get("author"), dict):
                author_keys.update(set(message["author"]) - {"role"})
            if isinstance(message.get("content"), dict):
                content_keys.update(set(message["content"]) - {"content_type", "parts"})
    unselected = [entry for key, entry in mapping.items() if key not in visited]
    ignored_messages = sum(isinstance(entry, dict) and entry.get("message") is not None for entry in unselected)
    other_fields = sorted(set(conversation) - {
        "id", "conversation_id", "mapping", "current_node"})
    warnings = []
    if ignored_messages:
        warnings.append("other_conversation_branches_not_imported")
    if other_fields or message_keys or author_keys or content_keys:
        warnings.append("nontext_metadata_not_preserved")
    if rejected:
        warnings.append("unsupported_selected_messages_block_import")
    return {
        "schema": REPORT_SCHEMA,
        "source": "chatgpt-conversations-json",
        "scope": "one selected ancestry chain; not whole-account import",
        "selected_nodes": len(chain),
        "selected_messages": len(messages),
        "placeholder_nodes_not_imported": len(chain) - len(messages),
        "unselected_nodes": len(unselected),
        "unselected_message_nodes": ignored_messages,
        "rejected_selected_messages": rejected,
        "oversized_selected_messages": oversized,
        "unpreserved_field_names": {
            "conversation": other_fields,
            "messages": sorted(message_keys),
            "authors": sorted(author_keys),
            "contents": sorted(content_keys),
        },
        "warnings": warnings,
        "selected_text_importable": bool(messages) and not rejected,
        "entire_source_lossless": False,
        "external_requests": False,
    }


def import_conversation(conversations, conversation_id, goal):
    report = audit_conversation(conversations, conversation_id)
    if not report["selected_text_importable"]:
        raise ValueError("selected branch has empty or unsupported text messages; run audit-chatgpt")
    _, _, chain, _ = _select(conversations, conversation_id)
    messages = [_text(entry["message"]) for entry in chain if entry.get("message") is not None]
    envelope = {
        "schema": SCHEMA, "goal": goal, "source": "chatgpt-export",
        "messages": messages, "tool_events": [], "attachments": [],
    }
    validate_envelope(envelope)
    # Backward compatible fields of the original report.
    report["conversation_id"] = conversation_id
    report["other_branches_included"] = False
    report["loss_policy"] = "selected-text-fail-closed; nonselected-branches-and-metadata-reported"
    return envelope, report


def list_conversations(conversations, *, include_titles=False):
    """List import candidates without reading message bodies into the report."""
    if not isinstance(conversations, list):
        raise ValueError("invalid ChatGPT conversations export")
    result = []
    seen = set()
    for item in conversations:
        identifier = _id(item)
        if identifier in seen:
            raise ValueError("duplicate conversation ID")
        seen.add(identifier)
        mapping = item.get("mapping")
        current = item.get("current_node")
        selectable = isinstance(mapping, dict) and isinstance(current, str) and current in mapping
        record = {"id": identifier, "has_selected_branch": selectable,
                  "node_count": len(mapping) if isinstance(mapping, dict) else 0}
        if include_titles:
            title = item.get("title")
            record["title"] = title if isinstance(title, str) else None
        result.append(record)
    return {"schema": "owl-chatgpt-conversation-list-1", "conversations": result,
            "count": len(result), "titles_included": include_titles, "message_bodies_included": False}
