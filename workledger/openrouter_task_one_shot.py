"""One provider call for a redacted OWL project continuation, never raw agent history.

No native session migration is claimed. The source is a deliberately minimal,
non-secret summary of real OWL PR #19 work. Provider tool execution is disabled.
"""
import argparse
import json
import math
import os
from copy import deepcopy
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .openrouter_probe import (
    ALLOWED_MODEL, KEY_ENDPOINT, INFERENCE_ENDPOINT, _write_new, https_json,
)
from .portable import _decode, canonical, digest
from .provider_shape import describe_provider_response
from .vendor_requests import append_supplied_response, build_request

PERIOD_LIMIT_USD = 50.0
OUTPUT_TOKENS = 384
SOURCE = {
    "schema": "owl-context-envelope-1",
    "source": "redacted-owl-project-progress-summary",
    "goal": (
        "Review this unresolved OWL PR #19 P2 issue: a multimodal provider "
        "request can start with an assistant turn. Recommend the minimal "
        "fail-closed validation change, location, and two regression tests. "
        "Keep the answer under 250 words. Do not invent execution or test results."
    ),
    "messages": [
        {"role": "user", "content": (
            "We are continuing a real OWL portability project, but this is a "
            "redacted summary, not the original Claude Code JSONL session. "
            "OWL already verifies an offline 14-message Claude -> 15-message "
            "Codex file handoff, with explicit loss of native tool effects."
        )},
        {"role": "assistant", "content": (
            "Existing PR #19 review finding: in workledger/structured_vision.py, "
            "the multimodal dialogue check tests adjacent role alternation "
            "and presence of some user message but permits assistant-first "
            "sequences, which Anthropic and Gemini requests must reject. "
            "Make no changes to production Asya or other agent stores."
        )},
    ],
    "tool_events": [],
    "attachments": [],
}


def validate_key(data):
    obj = data.get("data") if isinstance(data, dict) else None
    if not isinstance(obj, dict):
        raise ValueError("missing OpenRouter key metadata")
    limit, remaining = obj.get("limit"), obj.get("limit_remaining")
    valid_num = lambda n: type(n) in (int, float) and math.isfinite(n)
    # A key may reset its cap by period; that is not a lifetime cap.
    # One bounded, no-retry request is permitted within the current $50 period.
    # Record resetting explicitly rather than claiming lifetime protection.
    if (not valid_num(limit) or not 0 < limit <= PERIOD_LIMIT_USD or
            not valid_num(remaining) or not 0.01 <= remaining <= limit or
            "limit_reset" not in obj or
            obj.get("is_management_key") is not False or
            obj.get("is_provisioning_key") is not False or
            obj.get("include_byok_in_limit") is not True):
        raise ValueError("existing OpenRouter key fails $50 current-period cap policy")
    return {"limit_usd": limit, "remaining_usd": remaining,
            "limit_periodically_resets": obj["limit_reset"] is not None}


def body():
    request = build_request(SOURCE, "openrouter", ALLOWED_MODEL,
                            max_output_tokens=OUTPUT_TOKENS)
    if request["endpoint"] != "/api/v1/chat/completions":
        raise ValueError("unexpected OpenRouter endpoint")
    data = dict(request["body"], stream=False, tool_choice="none",
                reasoning={"enabled": False}, usage={"include": True})
    if len(canonical(data)) > 12 * 1024:
        raise ValueError("request too large")
    return data


def project_visible_response(response, acknowledge_reasoning_loss):
    """Make only the explicitly accepted hidden-reasoning loss projection.

    The original response hash is retained in the provider shape and receipt.
    Hidden reasoning text is neither printed nor written to the OWL archive.
    Other unsupported structured fields still fail in the strict parser.
    """
    if not isinstance(response, dict):
        raise ValueError("invalid OpenRouter response")
    choices = response.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise ValueError("unsupported OpenRouter response choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    if not isinstance(message, dict):
        raise ValueError("missing OpenRouter assistant message")
    details = message.get("reasoning_details")
    if details in (None, []):
        return response, {
            "reasoning_details_omitted": False,
            "reasoning_details_item_count": 0,
            "reasoning_details_sha256": None,
        }
    if (not acknowledge_reasoning_loss or not isinstance(details, list)
            or not 0 < len(details) <= 128):
        raise ValueError("unsupported provider reasoning: explicit loss required")
    omitted_hash = digest(canonical(details))
    projected = deepcopy(response)
    projected["choices"][0]["message"]["reasoning_details"] = None
    return projected, {
        "reasoning_details_omitted": True,
        "reasoning_details_item_count": len(details),
        "reasoning_details_sha256": omitted_hash,
    }


def run(key, directory, transport=https_json, *, acknowledge_reasoning_loss=False):
    if not isinstance(key, str) or not key.startswith("sk-or-"):
        raise ValueError("missing OpenRouter key")
    if acknowledge_reasoning_loss is not True:
        raise ValueError("explicit hidden-reasoning loss acknowledgment required")
    output = Path(directory)
    if not output.is_absolute() or not output.parent.is_dir() or output.exists():
        raise ValueError("new absolute output directory required")
    request = body()
    prior = validate_key(transport("GET", KEY_ENDPOINT, key))
    output.mkdir(mode=0o700, exist_ok=False)
    request_hash = digest(canonical(request))
    _write_new(output / "attempt.json", {
        "state": "POST_OUTCOME_UNKNOWN", "no_retry": True,
        "request_sha256": request_hash, "preflight": prior,
        "provider_post_attempts_allowed": 1,
    })
    pack_bundle(SOURCE, {}, output / "source.owlpack")
    # The only paid request. Never retry a timeout or ambiguous failure.
    response = transport("POST", INFERENCE_ENDPOINT, key, request)
    _write_new(output / "provider-shape.json", describe_provider_response(response))
    if not isinstance(response, dict) or response.get("model") != ALLOWED_MODEL:
        raise ValueError("provider fallback or model mismatch")
    projected_response, hidden_loss = project_visible_response(
        response, acknowledge_reasoning_loss)
    updated = append_supplied_response(SOURCE, "openrouter", projected_response)
    usage = response.get("usage")
    if not isinstance(usage, dict):
        raise ValueError("missing provider usage")
    cost = usage.get("cost")
    if type(cost) not in (int, float) or not math.isfinite(cost) or not 0 <= cost <= 0.25:
        raise ValueError("provider-reported cost absent or above single-call review threshold")
    if (any(type(usage.get(k)) is not int or usage[k] < 0 for k in
            ("prompt_tokens", "completion_tokens"))):
        raise ValueError("missing provider token usage")
    pack_bundle(updated["envelope"], {}, output / "returned.owlpack")
    original, oa, _ = unpack_bundle(output / "source.owlpack")
    returned, ra, _ = unpack_bundle(output / "returned.owlpack")
    if (oa or ra or original != SOURCE or
            returned["messages"][:-2] != SOURCE["messages"] or
            returned["messages"][-1]["role"] != "assistant"):
        raise ValueError("OWL roundtrip verification mismatch")
    receipt = {
        "schema": "owl-openrouter-redacted-task-one-shot-1",
        "status": "PROVIDER_RESPONSE_VERIFIED",
        "source_kind": "redacted-summary-not-native-resume",
        "model_requested": ALLOWED_MODEL,
        "model_reported": response["model"],
        "source_sha256": digest(canonical(SOURCE)),
        "request_sha256": request_hash,
        "response_sha256": digest(canonical(response)),
        "projected_response_sha256": digest(canonical(projected_response)),
        "reasoning_details_omitted": hidden_loss["reasoning_details_omitted"],
        "reasoning_details_item_count": hidden_loss["reasoning_details_item_count"],
        "reasoning_details_sha256": hidden_loss["reasoning_details_sha256"],
        "returned_sha256": digest((output / "returned.owlpack").read_bytes()),
        "provider_reported_cost_usd": cost,
        "provider_reported_tokens_in": usage["prompt_tokens"],
        "provider_reported_tokens_out": usage["completion_tokens"],
        "key_period_limit_usd": prior["limit_usd"],
        "key_remaining_before_usd": prior["remaining_usd"],
        "key_limit_periodically_resets": prior["limit_periodically_resets"],
        "new_assistant_text_sha256": digest(updated["receipt"]["text"].encode()),
        "provider_post_attempts": 1,
        "tool_execution": False,
        "native_session_resumed": False,
        "provider_data_was_redacted": True,
        "no_retry": True,
    }
    _write_new(output / "receipt.json", receipt)
    return {
        "status": "PROVIDER_RESPONSE_VERIFIED",
        "model": ALLOWED_MODEL,
        "cost_usd": cost,
        "messages_before": len(SOURCE["messages"]),
        "messages_after": len(returned["messages"]),
        "native_resume": False,
        "output": str(output),
    }


def verify_saved_result(directory):
    """Verify an offline transferred evidence bundle, not provider identity.

    SHA-256 protects against accidental/incomplete transfer, not an attacker
    able to rewrite every receipt. This function never contacts OpenRouter.
    """
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("unsafe OpenRouter task evidence directory")
    expected = {
        "attempt.json", "provider-shape.json", "source.owlpack",
        "returned.owlpack", "receipt.json",
    }
    if {entry.name for entry in root.iterdir()} != expected:
        raise ValueError("incomplete or unexpected OpenRouter task evidence")
    bounds = {
        "attempt.json": 4096,
        "provider-shape.json": 16384,
        "source.owlpack": MAX_ZIP_BYTES,
        "returned.owlpack": MAX_ZIP_BYTES,
        "receipt.json": 16384,
    }
    contents = {}
    for name, limit in bounds.items():
        path = root / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
            raise ValueError("unsafe or oversized OpenRouter evidence file")
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("oversized OpenRouter evidence file")
        contents[name] = raw
    attempt = _decode(contents["attempt.json"])
    shape = _decode(contents["provider-shape.json"])
    receipt = _decode(contents["receipt.json"])
    if any(not isinstance(obj, dict) for obj in (attempt, shape, receipt)):
        raise ValueError("invalid OpenRouter evidence metadata")
    request_digest = digest(canonical(body()))
    if (attempt.get("state") != "POST_OUTCOME_UNKNOWN" or
            attempt.get("no_retry") is not True or
            attempt.get("provider_post_attempts_allowed") != 1 or
            attempt.get("request_sha256") != request_digest):
        raise ValueError("invalid OpenRouter attempt marker")
    if (receipt.get("schema") != "owl-openrouter-redacted-task-one-shot-1" or
            receipt.get("status") != "PROVIDER_RESPONSE_VERIFIED" or
            receipt.get("source_kind") != "redacted-summary-not-native-resume" or
            receipt.get("no_retry") is not True or
            receipt.get("provider_post_attempts") != 1 or
            receipt.get("tool_execution") is not False or
            receipt.get("native_session_resumed") is not False or
            receipt.get("provider_data_was_redacted") is not True or
            receipt.get("model_requested") != ALLOWED_MODEL or
            receipt.get("model_reported") != ALLOWED_MODEL or
            receipt.get("request_sha256") != request_digest):
        raise ValueError("invalid OpenRouter task receipt")
    if (receipt.get("source_sha256") != digest(canonical(SOURCE)) or
            receipt.get("returned_sha256") != digest(contents["returned.owlpack"]) or
            receipt.get("response_sha256") != shape.get("response_sha256") or
            shape.get("schema") != "owl-provider-shape-1" or
            shape.get("model") != ALLOWED_MODEL or
            shape.get("finish_reason") != "stop"):
        raise ValueError("OpenRouter evidence provenance mismatch")
    if (shape.get("assistant_text_sha256") != receipt.get("new_assistant_text_sha256") or
            shape.get("reported_cost_usd") != receipt.get("provider_reported_cost_usd") or
            shape.get("prompt_tokens") != receipt.get("provider_reported_tokens_in") or
            shape.get("completion_tokens") != receipt.get("provider_reported_tokens_out")):
        raise ValueError("OpenRouter model reply or usage mismatch")
    omission = receipt.get("reasoning_details_omitted")
    omitted_count = receipt.get("reasoning_details_item_count")
    omitted_digest = receipt.get("reasoning_details_sha256")
    projected_digest = receipt.get("projected_response_sha256")
    message_shape = shape.get("message_shape")
    detail_shape = message_shape.get("reasoning_details") if isinstance(message_shape, dict) else None
    if (type(omission) is not bool or type(omitted_count) is not int or
            not isinstance(projected_digest, str) or len(projected_digest) != 64 or
            any(ch not in "0123456789abcdef" for ch in projected_digest)):
        raise ValueError("invalid OpenRouter reasoning loss receipt")
    if omission:
        if (detail_shape != "array-nonempty" or not 1 <= omitted_count <= 128 or
                not isinstance(omitted_digest, str) or len(omitted_digest) != 64 or
                any(ch not in "0123456789abcdef" for ch in omitted_digest)):
            raise ValueError("hidden reasoning loss not disclosed")
    elif omitted_count != 0 or omitted_digest is not None or detail_shape == "array-nonempty":
        raise ValueError("unexpected OpenRouter hidden reasoning loss")
    cost = receipt.get("provider_reported_cost_usd")
    before = receipt.get("key_remaining_before_usd")
    cap = receipt.get("key_period_limit_usd")
    resetting = receipt.get("key_limit_periodically_resets")
    preflight = attempt.get("preflight")
    if (not isinstance(preflight, dict) or
            type(resetting) is not bool or
            preflight.get("limit_periodically_resets") is not resetting or
            preflight.get("limit_usd") != cap or
            preflight.get("remaining_usd") != before or
            type(cost) not in (int, float) or not math.isfinite(cost) or
            not 0 <= cost <= .25 or
            type(cap) not in (int, float) or not 0 < cap <= PERIOD_LIMIT_USD or
            type(before) not in (int, float) or not 0.01 <= before <= cap):
        raise ValueError("invalid OpenRouter cost evidence")
    original, original_assets, _ = unpack_bundle(root / "source.owlpack")
    returned, returned_assets, _ = unpack_bundle(root / "returned.owlpack")
    if (original_assets or returned_assets or original != SOURCE or
            returned["schema"] != SOURCE["schema"] or
            returned["source"] != SOURCE["source"] or
            returned["goal"] != SOURCE["goal"] or
            returned["tool_events"] or returned["attachments"] or
            returned["messages"][:-2] != SOURCE["messages"]):
        raise ValueError("OpenRouter archive history mismatch")
    goal, answer = returned["messages"][-2:]
    if (goal != {"role": "user", "content": "Continue this OWL task:\n" + SOURCE["goal"]} or
            answer.get("role") != "assistant" or
            not isinstance(answer.get("content"), str) or
            not answer["content"].strip() or
            digest(answer["content"].encode("utf-8")) != receipt["new_assistant_text_sha256"]):
        raise ValueError("OpenRouter continuation text mismatch")
    return {
        "status": "OFFLINE_EVIDENCE_VERIFIED",
        "messages": len(returned["messages"]),
        "source_messages": len(SOURCE["messages"]),
        "provider_model_reported": ALLOWED_MODEL,
        "provider_cost_reported_usd": cost,
        "authenticity_verified": False,
        "native_session_resumed": False,
        "network_calls": 0,
    }


def main():
    parser = argparse.ArgumentParser(prog="owl-openrouter-task")
    parser.add_argument("output_dir")
    parser.add_argument("--confirm-one-paid-call", action="store_true")
    parser.add_argument("--acknowledge-reasoning-loss", action="store_true",
                        help="allow hash-receipted omission of provider hidden reasoning")
    parser.add_argument("--verify-only", action="store_true",
                        help="offline verification; never use credentials or network")
    args = parser.parse_args()
    if args.verify_only:
        if args.confirm_one_paid_call or args.acknowledge_reasoning_loss:
            parser.error("verification and paid execution are mutually exclusive")
        result = verify_saved_result(args.output_dir)
    else:
        if not args.confirm_one_paid_call or not args.acknowledge_reasoning_loss:
            parser.error("explicit paid and hidden-reasoning-loss confirmation required")
        key = os.environ.get("OWL_OPENROUTER_TEST_KEY", "")
        result = run(key, args.output_dir, acknowledge_reasoning_loss=True)
        verify_saved_result(args.output_dir)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
