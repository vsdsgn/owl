"""Nonsecret diagnostics for provider responses before strict OWL parsing.

This intentionally stores only shape, field types, hashes and usage amounts,
NEVER raw message content, reasoning, credentials, request headers or prompts.
A failed text projection is still auditable without repeating a paid POST.
"""
from .portable import canonical, digest

MAX_PROVIDER_RESPONSE_BYTES = 64 * 1024
MAX_FIELD_COUNT = 64
MAX_FIELD_NAME = 80


def _field_kind(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "string-empty" if not value else "string-nonempty"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, list):
        return "array-empty" if not value else "array-nonempty"
    if isinstance(value, dict):
        return "object-empty" if not value else "object-nonempty"
    return "unsupported"


def _safe_shape_fields(value):
    if not isinstance(value, dict):
        return {"not_an_object": _field_kind(value)}
    if len(value) > MAX_FIELD_COUNT:
        raise ValueError("provider object has too many fields")
    result = {}
    for key, val in value.items():
        if not isinstance(key, str) or len(key) > MAX_FIELD_NAME:
            raise ValueError("provider field name too long")
        result[key] = _field_kind(val)
    return result


def describe_provider_response(response):
    """Safe diagnostics from a completed provider response, no raw text."""
    raw = canonical(response)
    if len(raw) > MAX_PROVIDER_RESPONSE_BYTES:
        raise ValueError("provider response too large to record safely")
    if not isinstance(response, dict):
        raise ValueError("provider response must be an object")
    choices = response.get("choices")
    first = choices[0] if isinstance(choices, list) and len(choices) == 1 else {}
    if not isinstance(first, dict):
        first = {}
    message = first.get("message")
    usage = response.get("usage")
    summary = {
        "schema": "owl-provider-shape-1",
        "response_sha256": digest(raw),
        "response_bytes": len(raw),
        "top_level_shape": _safe_shape_fields(response),
        "choices_count": len(choices) if isinstance(choices, list) else None,
        "choice_shape": _safe_shape_fields(first),
        "message_shape": _safe_shape_fields(message),
        "usage_shape": _safe_shape_fields(usage),
        "finish_reason": first.get("finish_reason")
            if isinstance(first.get("finish_reason"), str) else None,
    }
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, str):
            summary["assistant_text_sha256"] = digest(content.encode("utf-8"))
            summary["assistant_text_chars"] = len(content)
    if isinstance(response.get("id"), str) and 0 < len(response["id"]) <= 128:
        summary["generation_id"] = response["id"]
    if isinstance(response.get("model"), str) and 0 < len(response["model"]) <= 128:
        summary["model"] = response["model"]
    if isinstance(usage, dict):
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            value = usage.get(field)
            if type(value) is int and value >= 0:
                summary[field] = value
        value = usage.get("cost")
        if (type(value) in (int, float) and
                value >= 0 and value == value and value != float("inf")):
            summary["reported_cost_usd"] = value
    return summary
