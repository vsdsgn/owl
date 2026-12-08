"""Deterministic, offline 3-hop cross-provider JSON artifact conformance.

This is a test harness for OWL's wire adapters and fidelity receipts, NOT
a live LLM benchmark. Responses are hard-coded synthetic fixtures. No network
calls, credentials, tool execution, or native agent resumption are involved.
"""
import argparse
import itertools
import json
import os
import tempfile
from pathlib import Path

from .assets import pack_bundle
from .bridge import prepare, verify_prepared, accept, verify_accepted
from .portable import canonical, digest

SCHEMA = "owl-multihop-artifact-matrix-1"
MODELS = {
    "openai": "fixture-gpt",
    "openrouter": "fixture/deepseek",
    "anthropic": "fixture-claude",
    "gemini": "fixture-gemini",
}
INVARIANTS = ("persistent-task-id", "idempotent-completion", "no-network")
INITIAL = {
    "project": "Pocket Tasks",
    "invariants": list(INVARIANTS),
    "revision": 0,
    "steps": [],
}
GOAL = "Continue the synthetic Pocket Tasks JSON artifact, preserving all invariants."


def _artifact(text):
    try:
        value = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise ValueError("invalid JSON artifact") from exc
    if not isinstance(value, dict) or set(value) != {
        "project", "invariants", "revision", "steps"
    }:
        raise ValueError("unexpected artifact fields")
    if (value["project"] != "Pocket Tasks" or
            value["invariants"] != list(INVARIANTS) or
            type(value["revision"]) is not int or
            not 0 <= value["revision"] <= 3 or
            not isinstance(value["steps"], list) or
            len(value["steps"]) != value["revision"]):
        raise ValueError("artifact invariant lost")
    for index, entry in enumerate(value["steps"]):
        if (not isinstance(entry, dict) or
                set(entry) != {"hop", "provider", "previous_sha256"} or
                type(entry["hop"]) is not int or entry["hop"] != index + 1 or
                entry["provider"] not in MODELS or
                not isinstance(entry["previous_sha256"], str) or
                len(entry["previous_sha256"]) != 64 or
                any(ch not in "0123456789abcdef"
                    for ch in entry["previous_sha256"])):
            raise ValueError("invalid artifact revision record")
    return value


def _response(provider, text):
    if provider in ("openai", "openrouter"):
        return {"choices": [{
            "finish_reason": "stop",
            "message": {"role": "assistant", "content": text},
        }]}
    if provider == "anthropic":
        return {"content": [{"type": "text", "text": text}],
                "stop_reason": "end_turn"}
    if provider == "gemini":
        return {"candidates": [{"finishReason": "STOP",
                                "content": {"role": "model",
                                            "parts": [{"text": text}]}}]}
    raise ValueError("unknown provider fixture")


def _request_assistant_text(request):
    provider = request["provider"]
    body = request["body"]
    if provider in ("openai", "openrouter", "anthropic"):
        turns = body["messages"]
        assistants = [x["content"] for x in turns if x["role"] == "assistant"]
    else:
        assistants = [
            part["text"]
            for turn in body["contents"] if turn["role"] == "model"
            for part in turn["parts"]
        ]
    if not assistants:
        raise ValueError("missing prior assistant context")
    return assistants[-1]


def _run_route(route):
    seed_text = canonical(INITIAL).decode("utf-8")
    source = {
        "schema": "owl-context-envelope-1",
        "goal": GOAL,
        "source": "synthetic-multihop-matrix",
        "messages": [
            {"role": "user", "content": "Synthetic offline project specification"},
            {"role": "assistant", "content": seed_text},
        ],
        "tool_events": [], "attachments": [],
    }
    with tempfile.TemporaryDirectory(prefix="owl-multihop-") as directory:
        root = Path(directory)
        current = root / "source.owlpack"
        pack_bundle(source, {}, current)
        previous = INITIAL
        history_messages = 2
        for hop, provider in enumerate(route, 1):
            stage = root / ("prepare-" + str(hop))
            prepared = prepare(current, provider, MODELS[provider], stage,
                               max_output_tokens=256)
            if prepared["provider_calls_made"] != 0:
                raise ValueError("offline bridge unexpectedly called provider")
            env, _, request = verify_prepared(stage)
            before_text = canonical(previous).decode("utf-8")
            if (env["messages"][-1]["content"] != before_text or
                    _request_assistant_text(request) != before_text):
                raise ValueError("previous artifact not sent intact")
            new = {
                "project": previous["project"],
                "invariants": previous["invariants"][:],
                "revision": hop,
                "steps": previous["steps"] + [{
                    "hop": hop,
                    "provider": provider,
                    "previous_sha256": digest(canonical(previous)),
                }],
            }
            text = canonical(new).decode("utf-8")
            reply = root / ("response-" + str(hop) + ".json")
            reply.write_bytes(canonical(_response(provider, text)))
            accepted = root / ("accepted-" + str(hop))
            accept(stage, reply, accepted)
            updated, receipt = verify_accepted(accepted)
            if (receipt["network_permitted"] or receipt["origin_authenticated"] or
                    updated["tool_events"] or updated["attachments"] or
                    len(updated["messages"]) != history_messages + 2):
                raise ValueError("unsafe or incomplete bridge continuation")
            actual = _artifact(updated["messages"][-1]["content"])
            if actual != new or actual["steps"][-1]["previous_sha256"] != digest(canonical(previous)):
                raise ValueError("artifact data lost or predecessor changed")
            current = accepted / "context.owlpack"
            previous = actual
            history_messages = len(updated["messages"])
        return {"route": list(route), "final_revision": previous["revision"],
                "messages": history_messages,
                "final_sha256": digest(canonical(previous))}


def run_matrix():
    routes = [
        _run_route(route)
        for route in itertools.product(MODELS, repeat=3)
    ]
    if (len(routes) != 64 or any(r["final_revision"] != 3 or
                                 r["messages"] != 8 for r in routes)):
        raise ValueError("incomplete three-hop route matrix")
    return {
        "schema": SCHEMA,
        "provider_interfaces": list(MODELS),
        "hops_per_route": 3,
        "route_count": 64,
        "verified_hops": 192,
        "source_artifact_sha256": digest(canonical(INITIAL)),
        "routes_sha256": digest(canonical(routes)),
        "model_inference_performed": False,
        "provider_responses_are": "synthetic_fixtures",
        "provider_identity_authenticated": False,
        "provider_cost_usd": 0,
        "network_calls": 0,
        "tool_executions": 0,
        "native_agent_session_resumed": False,
        "project_files_deployed": False,
        "verification_scope": "text_json_artifact_continuity_only",
    }


def verify_report(path):
    p = Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 16384:
        raise ValueError("unsafe or oversized matrix report")
    raw = p.read_bytes()
    expected = canonical(run_matrix())
    if raw != expected:
        raise ValueError("matrix report differs from independently replayed fixtures")
    return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(
        prog="owl-multihop-matrix",
        description="Offline 64-route, 3-hop synthetic provider adapter audit")
    parser.add_argument("--new-report")
    parser.add_argument("--verify-report")
    args = parser.parse_args()
    if args.new_report and args.verify_report:
        parser.error("choose only one mode")
    if args.verify_report:
        result = verify_report(args.verify_report)
    else:
        result = run_matrix()
        if args.new_report:
            with os.fdopen(os.open(args.new_report,
                                  os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                                  0o600), "wb") as output:
                output.write(canonical(result))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
