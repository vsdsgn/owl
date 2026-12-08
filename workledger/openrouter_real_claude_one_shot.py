"""One real selected Claude->OWL 14-turn text handoff through OpenRouter.

Sensitive private request is injected ONLY from GitHub Actions secret, never
committed or printed. Full original native session and tool state are NOT
transferred. Output is stored privately; workflow encrypts before upload.
"""
import argparse
import json
import math
import os
import tempfile
from pathlib import Path

from .assets import pack_bundle, unpack_bundle
from .openrouter_probe import (
    ALLOWED_MODEL, KEY_ENDPOINT, INFERENCE_ENDPOINT, _write_new, https_json,
)
from .openrouter_task_one_shot import (
    project_visible_response, validate_key,
)
from .portable import _decode, canonical, digest
from .provider_shape import describe_provider_response
from .vendor_requests import (
    GOAL_PREFIX, append_supplied_response, build_request,
)

EXPECTED_REAL_REQUEST_SHA256 = "58f12b4bb4c429d8e8c9465dfc4231bbaee7ffab0d2343a59a3e47c39ef8f66d"
EXPECTED_MESSAGES = 14
EXPECTED_OMITTED_TOOL_RECORDS = 6
MAX_INPUT_BYTES = 16384
MAX_OUTPUT_TOKENS = 384


def parse_private_request(raw, expected_sha256=EXPECTED_REAL_REQUEST_SHA256):
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_INPUT_BYTES:
        raise ValueError("private OWL request must be bounded text")
    obj = _decode(raw.encode())
    if not isinstance(obj, dict) or set(obj) != {
        "model", "messages", "max_tokens", "stream",
        "tool_choice", "reasoning", "usage",
    }:
        raise ValueError("unexpected private provider request fields")
    if digest(canonical(obj)) != expected_sha256:
        raise ValueError("selected Claude OWL source request digest mismatch")
    turns = obj["messages"]
    if not isinstance(turns, list) or len(turns) != EXPECTED_MESSAGES + 1:
        raise ValueError("unexpected selected Claude visible message count")
    goal_turn = turns[-1]
    if (not isinstance(goal_turn, dict) or set(goal_turn) != {"role", "content"}
            or goal_turn["role"] != "user"
            or not isinstance(goal_turn["content"], str)
            or not goal_turn["content"].startswith(GOAL_PREFIX)):
        raise ValueError("missing explicit OWL handoff goal turn")
    goal = goal_turn["content"][len(GOAL_PREFIX):]
    if not goal.strip():
        raise ValueError("missing OWL goal")
    source = {
        "schema": "owl-context-envelope-1",
        "source": "verified-real-claude-visible-text-projection",
        "goal": goal,
        "messages": turns[:-1],
        "tool_events": [],
        "attachments": [],
    }
    exact = build_request(source, "openrouter", ALLOWED_MODEL,
                          max_output_tokens=MAX_OUTPUT_TOKENS)
    expected_body = dict(
        exact["body"], stream=False, tool_choice="none",
        reasoning={"enabled": False}, usage={"include": True},
    )
    if obj != expected_body:
        raise ValueError("request not a deterministic OWL provider projection")
    return source, obj


def run(key, request_raw, new_output, transport=https_json,
        *, expected_sha256=EXPECTED_REAL_REQUEST_SHA256):
    source, body = parse_private_request(request_raw, expected_sha256)
    if not isinstance(key, str) or not key.startswith("sk-or-"):
        raise ValueError("missing dedicated OpenRouter key")
    out = Path(new_output)
    if not out.is_absolute() or not out.parent.is_dir() or out.exists():
        raise ValueError("new absolute result directory required")
    before = validate_key(transport("GET", KEY_ENDPOINT, key))
    out.mkdir(mode=0o700, exist_ok=False)
    _write_new(out / "attempt.json", {
        "schema": "owl-real-claude-openrouter-attempt-1",
        "request_sha256": expected_sha256,
        "preflight": before,
        "paid_post_attempts_allowed": 1,
        "no_retry": True,
        "state": "POST_OUTCOME_UNKNOWN",
    })
    pack_bundle(source, {}, out / "source.owlpack")
    # Exactly one paid POST, never retry if the outcome is unknown.
    response = transport("POST", INFERENCE_ENDPOINT, key, body)
    _write_new(out / "provider-shape.json", describe_provider_response(response))
    if not isinstance(response, dict) or response.get("model") != ALLOWED_MODEL:
        raise ValueError("provider returned unsupported/fallback model")
    projected, loss = project_visible_response(response, True)
    updated = append_supplied_response(source, "openrouter", projected)
    usage = response.get("usage")
    if not isinstance(usage, dict):
        raise ValueError("provider usage absent")
    cost = usage.get("cost")
    if type(cost) not in (float, int) or not math.isfinite(cost) or not 0 <= cost <= .25:
        raise ValueError("provider-reported cost invalid or above single-call threshold")
    for key_name in ("prompt_tokens", "completion_tokens"):
        if type(usage.get(key_name)) is not int or usage[key_name] < 0:
            raise ValueError("provider token usage invalid")
    pack_bundle(updated["envelope"], {}, out / "returned.owlpack")
    source_copy, _, _ = unpack_bundle(out / "source.owlpack")
    return_copy, _, _ = unpack_bundle(out / "returned.owlpack")
    if (source_copy != source or
            return_copy["messages"][:EXPECTED_MESSAGES] != source["messages"] or
            len(return_copy["messages"]) != EXPECTED_MESSAGES + 2):
        raise ValueError("real Claude history prefix mismatch")
    receipt = {
        "schema": "owl-real-claude-openrouter-one-shot-1",
        "status": "PROVIDER_REPLY_PROJECTED",
        "request_sha256": expected_sha256,
        "source_archive_sha256": digest((out/"source.owlpack").read_bytes()),
        "returned_archive_sha256": digest((out/"returned.owlpack").read_bytes()),
        "response_sha256": digest(canonical(response)),
        "model_reported": ALLOWED_MODEL,
        "provider_cost_reported_usd": cost,
        "prompt_tokens": usage["prompt_tokens"],
        "completion_tokens": usage["completion_tokens"],
        "source_visible_messages": EXPECTED_MESSAGES,
        "returned_visible_messages": len(return_copy["messages"]),
        "tool_records_omitted_prior_to_request": EXPECTED_OMITTED_TOOL_RECORDS,
        "reasoning_details_omitted": loss["reasoning_details_omitted"],
        "reasoning_details_item_count": loss["reasoning_details_item_count"],
        "reasoning_details_sha256": loss["reasoning_details_sha256"],
        "assistant_text_sha256": digest(updated["receipt"]["text"].encode()),
        "provider_post_attempts": 1,
        "tool_execution": False,
        "native_session_resumed": False,
        "source_was_real_selected_claude_visible_history": True,
        "native_tool_state_transferred": False,
    }
    _write_new(out / "receipt.json", receipt)
    return {
        "status": receipt["status"],
        "source_messages": EXPECTED_MESSAGES,
        "returned_messages": len(return_copy["messages"]),
        "model": ALLOWED_MODEL,
        "provider_reported_cost_usd": cost,
        "native_resume": False,
    }


def _valid_sha256(value):
    return (isinstance(value, str) and len(value) == 64
            and all(char in "0123456789abcdef" for char in value))


def _verify_receipt_semantics(receipt, attempt, shape, expected_sha256):
    """Check the saved loss/cost claims against independent shape metadata.

    The metadata is supplied evidence, not a cryptographic provider signature.
    """
    expected_fields = {
        "schema", "status", "request_sha256", "source_archive_sha256",
        "returned_archive_sha256", "response_sha256", "model_reported",
        "provider_cost_reported_usd", "prompt_tokens", "completion_tokens",
        "source_visible_messages", "returned_visible_messages",
        "tool_records_omitted_prior_to_request", "reasoning_details_omitted",
        "reasoning_details_item_count", "reasoning_details_sha256",
        "assistant_text_sha256", "provider_post_attempts",
        "tool_execution", "native_session_resumed",
        "source_was_real_selected_claude_visible_history",
        "native_tool_state_transferred",
    }
    if (set(receipt) != expected_fields or
            set(attempt) != {"schema", "request_sha256", "preflight",
                             "paid_post_attempts_allowed", "no_retry", "state"} or
            receipt["schema"] != "owl-real-claude-openrouter-one-shot-1" or
            receipt["status"] != "PROVIDER_REPLY_PROJECTED" or
            attempt["schema"] != "owl-real-claude-openrouter-attempt-1" or
            attempt["state"] != "POST_OUTCOME_UNKNOWN" or
            receipt["request_sha256"] != expected_sha256 or
            attempt["request_sha256"] != expected_sha256 or
            attempt["paid_post_attempts_allowed"] != 1 or
            attempt["no_retry"] is not True or
            receipt["provider_post_attempts"] != 1 or
            receipt["tool_execution"] is not False or
            receipt["native_session_resumed"] is not False or
            receipt["native_tool_state_transferred"] is not False or
            receipt["source_was_real_selected_claude_visible_history"] is not True or
            receipt["source_visible_messages"] != EXPECTED_MESSAGES or
            receipt["returned_visible_messages"] != EXPECTED_MESSAGES + 2 or
            receipt["tool_records_omitted_prior_to_request"] !=
                EXPECTED_OMITTED_TOOL_RECORDS or
            receipt["model_reported"] != ALLOWED_MODEL or
            shape.get("model") != ALLOWED_MODEL or
            shape.get("finish_reason") != "stop"):
        raise ValueError("provider receipt semantics mismatch")
    preflight = attempt.get("preflight")
    if (not isinstance(preflight, dict) or
            set(preflight) != {"limit_usd", "remaining_usd",
                              "limit_periodically_resets"} or
            type(preflight["limit_periodically_resets"]) is not bool or
            type(preflight["limit_usd"]) not in (float, int) or
            type(preflight["remaining_usd"]) not in (float, int) or
            not math.isfinite(preflight["limit_usd"]) or
            not math.isfinite(preflight["remaining_usd"]) or
            not 0 < preflight["limit_usd"] <= 50 or
            not .01 <= preflight["remaining_usd"] <= preflight["limit_usd"]):
        raise ValueError("invalid stored key preflight policy")
    cost = receipt["provider_cost_reported_usd"]
    if (type(cost) not in (int, float) or not math.isfinite(cost) or
            not 0 <= cost <= .25 or shape.get("reported_cost_usd") != cost):
        raise ValueError("provider reported cost mismatch")
    for attr, shape_key in (("prompt_tokens", "prompt_tokens"),
                            ("completion_tokens", "completion_tokens")):
        val = receipt[attr]
        if type(val) is not int or val < 0 or shape.get(shape_key) != val:
            raise ValueError("provider reported usage mismatch")
    for name in ("source_archive_sha256", "returned_archive_sha256",
                 "response_sha256", "assistant_text_sha256"):
        if not _valid_sha256(receipt.get(name)):
            raise ValueError("invalid receipt digest")
    omitted = receipt["reasoning_details_omitted"]
    count = receipt["reasoning_details_item_count"]
    omission_hash = receipt["reasoning_details_sha256"]
    if (type(omitted) is not bool or type(count) is not int or
            not 0 <= count <= 128 or
            (omitted and (count == 0 or not _valid_sha256(omission_hash))) or
            (not omitted and (count != 0 or omission_hash is not None))):
        raise ValueError("unsupported hidden-reasoning omission receipt")


def verify_saved(directory, expected_sha256=EXPECTED_REAL_REQUEST_SHA256):
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("unsafe provider evidence directory")
    expected = {"attempt.json", "source.owlpack", "returned.owlpack",
                "provider-shape.json", "receipt.json"}
    if {p.name for p in root.iterdir()} != expected:
        raise ValueError("provider evidence inventory mismatch")
    files = {}
    for name in expected:
        p = root / name
        if p.is_symlink() or not p.is_file() or p.stat().st_size > 16384:
            raise ValueError("untrusted or oversized provider evidence")
        with p.open("rb") as stream:
            value = stream.read(16385)
        if len(value) > 16384:
            raise ValueError("oversized provider evidence")
        files[name] = value
    receipt = _decode(files["receipt.json"])
    attempt = _decode(files["attempt.json"])
    shape = _decode(files["provider-shape.json"])
    if not all(isinstance(x, dict) for x in (receipt, attempt, shape)):
        raise ValueError("provider evidence objects required")
    _verify_receipt_semantics(receipt, attempt, shape, expected_sha256)
    if (receipt.get("source_archive_sha256") != digest(files["source.owlpack"])
            or receipt.get("returned_archive_sha256") != digest(files["returned.owlpack"])
            or receipt.get("response_sha256") != shape.get("response_sha256")
            or receipt.get("assistant_text_sha256") != shape.get("assistant_text_sha256")):
        raise ValueError("provider evidence checksums mismatch")
    # Decode only the exact bytes already bounded and hashed, not paths that
    # may be changed between verification and ZIP parsing.
    with tempfile.TemporaryDirectory(prefix="owl-real-evidence-") as temp:
        old_file = Path(temp) / "source.owlpack"
        new_file = Path(temp) / "returned.owlpack"
        old_file.write_bytes(files["source.owlpack"])
        new_file.write_bytes(files["returned.owlpack"])
        source, srcassets, _ = unpack_bundle(old_file)
        returned, dstassets, _ = unpack_bundle(new_file)
    if srcassets or dstassets or source["tool_events"] or source["attachments"]:
        raise ValueError("tools or assets in provider text package")
    if (source["source"] != "verified-real-claude-visible-text-projection" or
            len(source["messages"]) != EXPECTED_MESSAGES or
            len(returned["messages"]) != EXPECTED_MESSAGES + 2):
        raise ValueError("invalid provider continuation source or count")
    answer = returned["messages"][-1]
    if (set(answer) != {"role", "content"} or
            answer["role"] != "assistant" or
            not isinstance(answer["content"], str) or
            not answer["content"].strip() or
            digest(answer["content"].encode()) != receipt["assistant_text_sha256"]):
        raise ValueError("invalid provider continuation assistant text")
    expected_returned = dict(source, messages=source["messages"] + [
        {"role": "user", "content": GOAL_PREFIX + source["goal"]}, answer,
    ])
    if returned != expected_returned:
        raise ValueError("provider continuation changed original OWL evidence")
    original_request = build_request(
        source, "openrouter", ALLOWED_MODEL, max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    body = dict(original_request["body"], stream=False,
                tool_choice="none", reasoning={"enabled":False},
                usage={"include":True})
    if digest(canonical(body)) != expected_sha256:
        raise ValueError("source history no longer matches real Claude request")
    return {
        "status": "VERIFIED_OFFLINE_PROVIDER_EVIDENCE",
        "source_messages": EXPECTED_MESSAGES,
        "returned_messages": EXPECTED_MESSAGES+2,
        "provider_reported_cost_usd": receipt["provider_cost_reported_usd"],
        "model": ALLOWED_MODEL,
        "network_calls_during_verification": 0,
        "native_session_resumed": False,
        "provider_authenticity_verified": False,
    }


def main():
    p = argparse.ArgumentParser(prog="owl-openrouter-real-claude")
    p.add_argument("new_result_directory")
    p.add_argument("--confirm-one-paid-call", action="store_true")
    p.add_argument("--confirm-private-history-disclosure", action="store_true")
    args = p.parse_args()
    if not args.confirm_one_paid_call or not args.confirm_private_history_disclosure:
        p.error("explicit one paid call and private history disclosure flags required")
    payload = os.environ.get("OWL_PRIVATE_REAL_CLAUDE_REQUEST", "")
    key = os.environ.get("OWL_OPENROUTER_TEST_KEY", "")
    # Validate private request before contacting the provider or touching output.
    parse_private_request(payload)
    result = run(key, payload, args.new_result_directory)
    verify_saved(args.new_result_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
