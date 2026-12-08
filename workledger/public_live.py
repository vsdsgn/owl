"""Explicitly authorized, bounded OpenRouter text continuation for public OWL.

This is one paid model turn from a verified OWL text handoff, NOT a native agent
resume or tool execution. No automatic retry if the POST outcome is ambiguous.
All provider evidence is unsigned and its reported billing unverified.
"""
import json
import math
import os
import stat
from copy import deepcopy
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .mvp_cli import verify_mvp
from .portable import _decode, canonical, digest
from .provider_response_projection import append_with_declared_loss
from .provider_shape import describe_provider_response
from .public_transport import KEY_URL, CHAT_URL, openrouter_https
from .vendor_requests import GOAL_PREFIX, build_request

SCHEMA = "owl-public-openrouter-live-1"
ALLOW_MODELS = frozenset(("google/gemini-3.1-flash-lite",
                          "openai/gpt-4.1-mini"))
STAGE_FILES = frozenset({"source.owlpack", "attempt.json",
                         "provider-shape.json", "returned.owlpack", "receipt.json"})
MAX_TOKENS = 256
MAX_REPORTED_COST_USD = 0.25


def _file(path, limit):
    p = Path(path)
    if not stat.S_ISREG(p.lstat().st_mode) or p.stat().st_size > limit:
        raise ValueError("unsafe or oversized evidence file")
    with p.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("oversized evidence file")
    return raw


def _private_write(path, data):
    if isinstance(data, (dict, list)):
        data = canonical(data)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                 getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _preflight(response, max_key_cap):
    if not _number(max_key_cap) or not 0 < max_key_cap <= 50:
        raise ValueError("max key cap must be between 0 and 50 USD")
    if not isinstance(response, dict) or not isinstance(response.get("data"), dict):
        raise ValueError("provider key preflight missing")
    data = response["data"]
    limit, remaining = data.get("limit"), data.get("limit_remaining")
    if (not _number(limit) or not 0 < limit <= max_key_cap or
            not _number(remaining) or
            not 0.01 <= remaining <= limit or
            data.get("is_management_key") is not False or
            data.get("is_provisioning_key") is not False or
            data.get("include_byok_in_limit") is not True):
        raise ValueError("provider key must have a suitable enforced current-period limit")
    return {"limit_usd": limit, "remaining_usd": remaining,
            "approved_max_key_cap_usd": max_key_cap}


def _request(source, model):
    if model not in ALLOW_MODELS:
        raise ValueError("model is not in the reviewed low-cost allowlist")
    request = build_request(source, "openrouter", model,
                            max_output_tokens=MAX_TOKENS)
    body = dict(request["body"], stream=False, tool_choice="none",
                reasoning={"enabled": False}, usage={"include": True})
    if len(canonical(body)) > 16 * 1024:
        raise ValueError("request too large for bounded provider transport")
    return body


def _source_from_mvp(source_dir):
    checked = verify_mvp(source_dir)
    if checked["destination"] != "request-openrouter":
        raise ValueError("input package must target OpenRouter")
    root = Path(source_dir)
    raw = _file(root / "route/context.owlpack", MAX_ZIP_BYTES)
    envelope, assets, _ = unpack_bundle(root / "route/context.owlpack")
    if assets or envelope["tool_events"] or envelope["attachments"]:
        raise ValueError("model calls cannot carry tools/media")
    target = _decode(_file(root / "route/target.json", 64 * 1024))
    if not isinstance(target, dict) or target.get("provider") != "openrouter":
        raise ValueError("unverified provider target")
    if target.get("network_permitted") is not False:
        raise ValueError("source output was not inert")
    model = target.get("body", {}).get("model")
    if model not in ALLOW_MODELS:
        raise ValueError("unsupported public live model")
    # The inert request must match the exact source archive and model.
    original = build_request(envelope, "openrouter", model,
                             max_output_tokens=MAX_TOKENS)
    if target != original:
        raise ValueError("source request diverges from OWL archive")
    return envelope, raw, model


def _expected_messages(source, assistant_text):
    result = deepcopy(source)
    if result["messages"] and result["messages"][-1]["role"] == "user":
        last = result["messages"][-1]
        last["content"] += "\n\n" + GOAL_PREFIX + source["goal"]
    else:
        result["messages"].append({"role": "user",
                                    "content": GOAL_PREFIX + source["goal"]})
    result["messages"].append({"role": "assistant", "content": assistant_text})
    return result


def run_one(source_dir, output_dir, key, transport=openrouter_https, *,
            confirm_paid=False, acknowledge_context=False,
            acknowledge_reasoning_loss=False, max_key_cap_usd=1.0):
    if (confirm_paid is not True or acknowledge_context is not True or
            acknowledge_reasoning_loss is not True):
        raise ValueError("paid call, context disclosure and reasoning-loss acknowledgements required")
    if not isinstance(key, str) or not key.startswith("sk-or-") or len(key) < 20:
        raise ValueError("OpenRouter key must be supplied in the environment")
    if not _number(max_key_cap_usd) or not 0 < max_key_cap_usd <= 50:
        raise ValueError("invalid provider-side key cap")
    destination = Path(output_dir).absolute()
    if destination.exists() or destination.is_symlink() or not destination.parent.is_dir():
        raise ValueError("output must be a new local directory")

    source, raw, model = _source_from_mvp(source_dir)
    body = _request(source, model)
    preflight = _preflight(transport("GET", KEY_URL, key), max_key_cap_usd)
    destination.mkdir(mode=0o700, exist_ok=False)
    _private_write(destination / "source.owlpack", raw)
    attempt = {
        "schema": SCHEMA, "model": model,
        "request_sha256": digest(canonical(body)),
        "source_sha256": digest(raw), "preflight": preflight,
        "state": "POST_OUTCOME_UNKNOWN", "max_paid_attempts": 1,
        "automatic_retry": False,
    }
    _private_write(destination / "attempt.json", attempt)

    # Exactly one POST. Never retry, even if the connection times out.
    response = transport("POST", CHAT_URL, key, body)
    _private_write(destination / "provider-shape.json",
                   describe_provider_response(response))
    if not isinstance(response, dict) or response.get("model") != model:
        raise ValueError("provider used a different model")
    usage = response.get("usage")
    if not isinstance(usage, dict):
        raise ValueError("missing reported provider usage")
    cost = usage.get("cost")
    if not _number(cost) or not 0 <= cost <= MAX_REPORTED_COST_USD:
        raise ValueError("provider-reported cost exceeds review threshold")
    if any(type(usage.get(field)) is not int or usage[field] < 0 for field in
           ("prompt_tokens", "completion_tokens")):
        raise ValueError("provider token usage missing")
    returned, loss = append_with_declared_loss(
        source, "openrouter", response, allow_reasoning_loss=True)
    archive = destination / "returned.owlpack"
    pack_bundle(returned, {}, archive)
    original, assets, _ = unpack_bundle(archive)
    if assets or original != returned:
        raise ValueError("returned OWL archive cannot be independently restored")

    receipt = {
        "schema": SCHEMA, "status": "PROVIDER_TEXT_SAVED_UNSIGNED",
        "model": model, "request_sha256": digest(canonical(body)),
        "source_sha256": digest(raw),
        "returned_sha256": digest(_file(archive, MAX_ZIP_BYTES)),
        "response_sha256": digest(canonical(response)),
        "assistant_sha256": digest(returned["messages"][-1]["content"].encode()),
        "provider_reported_cost_usd": cost,
        "tokens_in": usage["prompt_tokens"],
        "tokens_out": usage["completion_tokens"],
        "hidden_fields_dropped": loss["hidden_reasoning_field_names_dropped"],
        "private_context_sent": True, "paid_post_attempts": 1,
        "tools_executed": 0, "native_agent_resumed": False,
        "provider_response_authenticated": False, "no_retry": True,
    }
    _private_write(destination / "receipt.json", receipt)
    return verify_saved(destination)


def verify_saved(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir() or {
            p.name for p in root.iterdir()} != STAGE_FILES:
        raise ValueError("incomplete or unexpected live evidence")
    source_bytes = _file(root / "source.owlpack", MAX_ZIP_BYTES)
    returned_bytes = _file(root / "returned.owlpack", MAX_ZIP_BYTES)
    source, assets, _ = unpack_bundle(root / "source.owlpack")
    returned, destination_assets, _ = unpack_bundle(root / "returned.owlpack")
    if assets or destination_assets or source["tool_events"] or source["attachments"]:
        raise ValueError("unsupported transferred tool evidence")
    attempt = _decode(_file(root / "attempt.json", 4096))
    shape = _decode(_file(root / "provider-shape.json", 16 * 1024))
    receipt = _decode(_file(root / "receipt.json", 16 * 1024))
    if not all(isinstance(v, dict) for v in (attempt, shape, receipt)):
        raise ValueError("invalid saved evidence metadata")
    if set(attempt) != {
        "schema", "model", "request_sha256", "source_sha256", "preflight",
        "state", "max_paid_attempts", "automatic_retry"
    } or set(receipt) != {
        "schema", "status", "model", "request_sha256", "source_sha256",
        "returned_sha256", "response_sha256", "assistant_sha256",
        "provider_reported_cost_usd", "tokens_in", "tokens_out",
        "hidden_fields_dropped", "private_context_sent", "paid_post_attempts",
        "tools_executed", "native_agent_resumed",
        "provider_response_authenticated", "no_retry"
    }:
        raise ValueError("unexpected evidence receipt fields")
    model = attempt["model"]
    req_hash = digest(canonical(_request(source, model)))
    if (attempt["schema"] != SCHEMA or receipt["schema"] != SCHEMA or
            receipt["status"] != "PROVIDER_TEXT_SAVED_UNSIGNED" or
            attempt["state"] != "POST_OUTCOME_UNKNOWN" or
            attempt["request_sha256"] != req_hash or
            receipt["request_sha256"] != req_hash or
            attempt["source_sha256"] != digest(source_bytes) or
            receipt["source_sha256"] != digest(source_bytes) or
            attempt["max_paid_attempts"] != 1 or
            attempt["automatic_retry"] is not False or
            receipt["paid_post_attempts"] != 1 or
            receipt["tools_executed"] != 0 or
            receipt["native_agent_resumed"] is not False or
            receipt["provider_response_authenticated"] is not False or
            receipt["private_context_sent"] is not True or
            receipt["no_retry"] is not True or
            receipt["model"] != model or shape.get("model") != model or
            shape.get("finish_reason") != "stop" or
            receipt["response_sha256"] != shape.get("response_sha256") or
            receipt["returned_sha256"] != digest(returned_bytes)):
        raise ValueError("live evidence provenance mismatch")
    prior = attempt["preflight"]
    if not isinstance(prior, dict) or set(prior) != {
            "limit_usd", "remaining_usd", "approved_max_key_cap_usd"}:
        raise ValueError("missing recorded key limit")
    if not all(_number(prior[k]) for k in prior):
        raise ValueError("invalid preflight cap numbers")
    if not (0 < prior["limit_usd"] <= prior["approved_max_key_cap_usd"] <= 50
            and 0.01 <= prior["remaining_usd"] <= prior["limit_usd"]):
        raise ValueError("key cap not proven within recorded allowance")
    cost = receipt["provider_reported_cost_usd"]
    if not _number(cost) or not 0 <= cost <= MAX_REPORTED_COST_USD:
        raise ValueError("missing or excessive provider reported cost")
    if cost != shape.get("reported_cost_usd"):
        raise ValueError("provider cost differs from response metadata")
    if (type(receipt["tokens_in"]) is not int or receipt["tokens_in"] < 0 or
            type(receipt["tokens_out"]) is not int or receipt["tokens_out"] < 0 or
            receipt["tokens_in"] != shape.get("prompt_tokens") or
            receipt["tokens_out"] != shape.get("completion_tokens")):
        raise ValueError("provider token usage mismatch")
    lost = receipt["hidden_fields_dropped"]
    if (not isinstance(lost, list) or lost != sorted(set(lost)) or
            any(value not in ("reasoning", "reasoning_details") for value in lost)):
        raise ValueError("invalid reasoning loss receipt")
    fields = shape.get("message_shape")
    if not isinstance(fields, dict):
        raise ValueError("missing response shape")
    for field in ("reasoning", "reasoning_details"):
        substantive = fields.get(field) in ("string-nonempty", "array-nonempty")
        if (field in lost) != substantive:
            raise ValueError("reasoning loss omitted from receipt")
    if len(returned["messages"]) < 2:
        raise ValueError("no continued dialogue")
    answer = returned["messages"][-1]
    if (set(answer) != {"role", "content"} or
            answer["role"] != "assistant" or
            not isinstance(answer["content"], str) or
            not answer["content"].strip() or
            digest(answer["content"].encode()) != receipt["assistant_sha256"] or
            shape.get("assistant_text_sha256") != receipt["assistant_sha256"]):
        raise ValueError("invalid returned assistant answer")
    expected = _expected_messages(source, answer["content"])
    if returned != expected:
        raise ValueError("returned conversation differs from transmitted request")

    return {
        "status": "VERIFIED_ONE_LIVE_OPENROUTER_TEXT_HANDOFF",
        "model": model,
        "input_messages": len(source["messages"]),
        "output_messages": len(returned["messages"]),
        "provider_reported_cost_usd": cost,
        "network_calls_during_verification": 0,
        "tools_executed": 0,
        "native_agent_resumed": False,
        "provider_response_authenticated": False,
        "reasoning_fields_dropped": lost,
    }
