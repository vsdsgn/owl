"""Two real, bounded synthetic model turns through verified OWL archives.

This explicitly tests text continuity and provider transport, NOT native
agent resume, arbitrary model support, tool execution or key portability.
The only credential is provided via the GitHub Action secret environment.
"""
import argparse
import json
import math
import os
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .openrouter_probe import KEY_ENDPOINT, INFERENCE_ENDPOINT, https_json, _write_new
from .openrouter_task_one_shot import validate_key, project_visible_response
from .portable import canonical, digest, _decode
from .provider_shape import describe_provider_response
from .vendor_requests import GOAL_PREFIX, build_request, append_supplied_response

SCHEMA = "owl-live-two-model-chain-1"
MODELS = ("google/gemini-3.1-flash-lite", "openai/gpt-4.1-mini")
GOALS = (
    "Draft a short specification for a minimal offline-only task-list app. "
    "Name its core data types, two invariants, and one tricky edge case. "
    "Do not claim to have run code. Use fewer than 120 words.",
    "Review the previous assistant's specification critically. "
    "Name one concrete correctness issue and one security issue, "
    "then give exactly two specific regression tests. "
    "No tools, code execution or claims of actual testing. "
    "Keep the answer under 120 words.",
)
SOURCE = {
    "schema": "owl-context-envelope-1",
    "source": "synthetic-two-independent-models",
    "goal": GOALS[0],
    "messages": [
        {"role": "user",
         "content": "Synthetic task: design a tiny local task-list application."},
        {"role": "assistant",
         "content": "Start with tasks, completion state, and explicit storage."},
    ],
    "tool_events": [],
    "attachments": [],
}
MAX_OUTPUT = 280
MAX_STAGE_USD = 0.25
ROOT_FILES = frozenset({"source.owlpack", "first", "second"})
STAGE_FILES = frozenset({"attempt.json", "provider-shape.json",
                         "returned.owlpack", "receipt.json"})
MAX_SMALL = 16384


def _read(path, limit=MAX_SMALL):
    p = Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > limit:
        raise ValueError("unsafe or oversized chain evidence")
    with p.open("rb") as file:
        raw = file.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("oversized chain evidence")
    return raw


def _pack(envelope, path):
    pack_bundle(envelope, {}, path)
    verified, assets, _ = unpack_bundle(path)
    if assets or verified != envelope:
        raise ValueError("OWL archive roundtrip failed")


def _body(envelope, model):
    payload = build_request(envelope, "openrouter", model,
                            max_output_tokens=MAX_OUTPUT)
    if payload["endpoint"] != "/api/v1/chat/completions":
        raise ValueError("incorrect model endpoint")
    body = dict(payload["body"], stream=False, tool_choice="none",
                reasoning={"enabled": False}, usage={"include": True})
    if len(canonical(body)) > 16 * 1024:
        raise ValueError("chain context exceeds API request limit")
    return body


def _response_usage(response, model):
    if not isinstance(response, dict) or response.get("model") != model:
        raise ValueError("model fallback or wrong provider response")
    usage = response.get("usage")
    if not isinstance(usage, dict):
        raise ValueError("missing provider usage")
    cost = usage.get("cost")
    if type(cost) not in (int, float) or not math.isfinite(cost) or not 0 <= cost <= MAX_STAGE_USD:
        raise ValueError("invalid or excessive provider reported cost")
    for name in ("prompt_tokens", "completion_tokens"):
        if type(usage.get(name)) is not int or usage[name] < 0:
            raise ValueError("missing provider token usage")
    return cost, usage


def _stage(stage, index, source, key, transport):
    model = MODELS[index]
    request = _body(source, model)
    # Readiness is free. Each stage has a new preflight and durable marker.
    preflight = validate_key(transport("GET", KEY_ENDPOINT, key))
    stage.mkdir(mode=0o700, exist_ok=False)
    _write_new(stage / "attempt.json", {
        "schema": SCHEMA, "step": index + 1, "model": model,
        "request_sha256": digest(canonical(request)),
        "preflight": preflight, "state": "POST_OUTCOME_UNKNOWN",
        "max_paid_attempts": 1, "auto_retry": False,
    })
    # No retry on timeouts, crashes or ambiguous provider replies.
    response = transport("POST", INFERENCE_ENDPOINT, key, request)
    _write_new(stage / "provider-shape.json",
               describe_provider_response(response))
    cost, usage = _response_usage(response, model)
    projected, loss = project_visible_response(response, True)
    result = append_supplied_response(source, "openrouter", projected)
    _pack(result["envelope"], stage / "returned.owlpack")
    receipt = {
        "schema": SCHEMA, "step": index + 1, "model": model,
        "request_sha256": digest(canonical(request)),
        "source_sha256": digest(canonical(source)),
        "response_sha256": digest(canonical(response)),
        "visible_answer_sha256": digest(result["receipt"]["text"].encode()),
        "returned_archive_sha256": digest(_read(stage / "returned.owlpack", MAX_ZIP_BYTES)),
        "reported_cost_usd": cost,
        "tokens_in": usage["prompt_tokens"],
        "tokens_out": usage["completion_tokens"],
        "reasoning_loss": loss,
        "paid_post_attempts": 1, "tool_calls_executed": 0,
        "native_agent_resumed": False, "no_retry": True,
    }
    _write_new(stage / "receipt.json", receipt)
    return result["envelope"]


def run(key, output, transport=https_json):
    if not isinstance(key, str) or not key.startswith("sk-or-"):
        raise ValueError("a dedicated OpenRouter key is required")
    target = Path(output)
    if not target.is_absolute() or not target.parent.is_dir() or target.exists():
        raise ValueError("new absolute output directory required")
    root = target
    root.mkdir(mode=0o700, exist_ok=False)
    _pack(SOURCE, root / "source.owlpack")
    first = _stage(root / "first", 0, SOURCE, key, transport)
    second_source = dict(first, goal=GOALS[1])
    _stage(root / "second", 1, second_source, key, transport)
    return verify_saved(root)


def verify_saved(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir() or {p.name for p in root.iterdir()} != ROOT_FILES:
        raise ValueError("unexpected chain evidence inventory")
    input_data = _read(root / "source.owlpack", MAX_ZIP_BYTES)
    seed, assets, _ = unpack_bundle(root / "source.owlpack")
    if assets or seed != SOURCE:
        raise ValueError("non-synthetic or altered input archive")
    previous = seed
    costs = []
    for index, name in enumerate(("first", "second")):
        stage = root / name
        if (stage.is_symlink() or not stage.is_dir() or
                {p.name for p in stage.iterdir()} != STAGE_FILES):
            raise ValueError("incomplete chain step")
        receipt = _decode(_read(stage / "receipt.json"))
        attempt = _decode(_read(stage / "attempt.json"))
        shape = _decode(_read(stage / "provider-shape.json"))
        if not all(isinstance(x, dict) for x in (receipt, attempt, shape)):
            raise ValueError("invalid chain evidence metadata")
        model = MODELS[index]
        source = dict(previous, goal=GOALS[index]) if index else previous
        req_hash = digest(canonical(_body(source, model)))
        if (set(attempt) != {"schema", "step", "model", "request_sha256",
                             "preflight", "state", "max_paid_attempts", "auto_retry"} or
            attempt["schema"] != SCHEMA or attempt["step"] != index + 1 or
            attempt["model"] != model or attempt["request_sha256"] != req_hash or
            attempt["state"] != "POST_OUTCOME_UNKNOWN" or
            attempt["max_paid_attempts"] != 1 or
            attempt["auto_retry"] is not False):
            raise ValueError("invalid chain pre-POST attempt marker")
        preflight = attempt["preflight"]
        if (not isinstance(preflight, dict) or
                set(preflight) != {"limit_usd", "remaining_usd",
                                   "limit_periodically_resets"} or
                type(preflight["limit_periodically_resets"]) is not bool or
                type(preflight["limit_usd"]) not in (int, float) or
                type(preflight["remaining_usd"]) not in (int, float) or
                not math.isfinite(preflight["limit_usd"]) or
                not math.isfinite(preflight["remaining_usd"]) or
                not 0 < preflight["limit_usd"] <= 50 or
                not 0.01 <= preflight["remaining_usd"] <= preflight["limit_usd"]):
            raise ValueError("invalid provider-side key cap preflight")
        if index and preflight["remaining_usd"] > prior_balance:
            raise ValueError("key remaining balance unexpectedly increased")
        prior_balance = preflight["remaining_usd"]
        cost = receipt.get("reported_cost_usd")
        if (type(cost) not in (int, float) or not math.isfinite(cost) or
                not 0 <= cost <= MAX_STAGE_USD or
                shape.get("reported_cost_usd") != cost):
            raise ValueError("reported cost differs from evidence")
        tokens = (receipt.get("tokens_in"), receipt.get("tokens_out"))
        if (any(type(x) is not int or x < 0 for x in tokens) or
                shape.get("prompt_tokens") != tokens[0] or
                shape.get("completion_tokens") != tokens[1]):
            raise ValueError("token usage differs from evidence")
        lost = receipt.get("reasoning_loss")
        field = shape.get("message_shape", {}).get("reasoning_details")
        if (not isinstance(lost, dict) or set(lost) != {
            "reasoning_details_omitted", "reasoning_details_item_count",
            "reasoning_details_sha256"
        }):
            raise ValueError("missing reasoning loss accounting")
        omitted, count, reasonhash = (lost["reasoning_details_omitted"],
                                     lost["reasoning_details_item_count"],
                                     lost["reasoning_details_sha256"])
        if (type(omitted) is not bool or type(count) is not int or
                (omitted and (field != "array-nonempty" or
                              not 1 <= count <= 128 or
                              not isinstance(reasonhash, str) or len(reasonhash) != 64)) or
                (not omitted and (count != 0 or reasonhash is not None or
                                  field == "array-nonempty"))):
            raise ValueError("reasoning omission evidence mismatch")
        if (set(receipt) != {
            "schema", "step", "model", "request_sha256", "source_sha256",
            "response_sha256", "visible_answer_sha256", "returned_archive_sha256",
            "reported_cost_usd", "tokens_in", "tokens_out", "reasoning_loss",
            "paid_post_attempts", "tool_calls_executed", "native_agent_resumed",
            "no_retry"
        } or receipt["schema"] != SCHEMA or receipt["step"] != index + 1 or
                receipt["model"] != model or receipt["request_sha256"] != req_hash or
                receipt["source_sha256"] != digest(canonical(source)) or
                receipt["response_sha256"] != shape.get("response_sha256") or
                shape.get("model") != model or shape.get("finish_reason") != "stop" or
                receipt["paid_post_attempts"] != 1 or
                receipt["tool_calls_executed"] != 0 or
                receipt["native_agent_resumed"] is not False or
                receipt["no_retry"] is not True):
            raise ValueError("invalid chain provenance receipt")
        archive_bytes = _read(stage / "returned.owlpack", MAX_ZIP_BYTES)
        if receipt["returned_archive_sha256"] != digest(archive_bytes):
            raise ValueError("returned archive SHA mismatch")
        continuation, assets, _ = unpack_bundle(stage / "returned.owlpack")
        answer = continuation["messages"][-1] if continuation["messages"] else {}
        if (assets or continuation["tool_events"] or continuation["attachments"] or
                not isinstance(answer, dict) or
                answer.get("role") != "assistant" or
                not isinstance(answer.get("content"), str) or
                not answer["content"].strip() or
                digest(answer["content"].encode()) != receipt["visible_answer_sha256"] or
                shape.get("assistant_text_sha256") != receipt["visible_answer_sha256"]):
            raise ValueError("returned OWL assistant evidence mismatch")
        expected_messages = source["messages"] + [
            {"role": "user", "content": GOAL_PREFIX + source["goal"]}, answer]
        if continuation != dict(source, messages=expected_messages):
            raise ValueError("chain transcript prefix not preserved")
        previous = continuation
        costs.append(cost)
    return {
        "status": "VERIFIED_TWO_REAL_MODEL_TEXT_HANDOFF_EVIDENCE",
        "source_messages": len(seed["messages"]),
        "continued_messages": len(previous["messages"]),
        "models": list(MODELS),
        "paid_provider_calls_reported": 2,
        "provider_cost_reported_usd": round(sum(costs), 8),
        "network_calls_during_verification": 0,
        "tool_calls_executed": 0,
        "native_agent_resumed": False,
        "provider_authenticity_verified": False,
    }


def main():
    cli = argparse.ArgumentParser(prog="owl-openrouter-two-model-chain")
    cli.add_argument("output_directory")
    cli.add_argument("--confirm-two-paid-calls", action="store_true")
    cli.add_argument("--verify-only", action="store_true")
    args = cli.parse_args()
    if args.verify_only:
        result = verify_saved(args.output_directory)
    else:
        if not args.confirm_two_paid_calls:
            cli.error("explicit --confirm-two-paid-calls required")
        key = os.environ.get("OWL_OPENROUTER_TEST_KEY", "")
        result = run(key, args.output_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
