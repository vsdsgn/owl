"""One-command offline next-hop continuation for reviewed OWL projects.

Every hop is immutable: preserve the previous verified source package,
accept one explicitly supplied response, prepare a new provider request and
verify the whole chain. No API calls, native agent sessions or tool replay.
"""
import argparse
import json
import os
import shutil
import stat
import tempfile
from pathlib import Path

from .assets import unpack_bundle
from .bridge import accept, prepare, verify_accepted, verify_prepared
from .portable import canonical, _decode, digest
from .project_source_bridge import _request_text, verify_route, _read
from .vendor_requests import PROVIDERS

SCHEMA = "owl-project-flow-1"
MAX_HOPS = 3
ADVANCED_FILES = {"previous", "accepted", "next-request", "receipt.json", "READY.json"}


def _directory(path):
    root = Path(path).absolute()
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("not an ordinary OWL project flow directory")
    return root


def _verify(root, depth=0):
    root = _directory(root)
    if depth > MAX_HOPS:
        raise ValueError("project flow exceeds maximum hops")
    names = {p.name for p in root.iterdir()}
    if "project.zip" in names:
        initial = verify_route(root)
        if (initial["status"] != "VERIFIED_PROJECT_SOURCE_IN_DESTINATION_REQUEST"
                or initial["provider_calls"] != 0):
            raise ValueError("unverified initial project source")
        env, _, _ = verify_prepared(root / "provider-request")
        source, assets, _ = unpack_bundle(root / "source.owlpack")
        if assets or source != env or len(source["messages"]) != 1:
            raise ValueError("initial project text context altered")
        initial_text = source["messages"][0]["content"]
        capsule_hash = digest(_read(root / "project.zip", 16 * 1024 * 1024))
        return {
            "pending": root / "provider-request",
            "hops": 0,
            "original_text": initial_text,
            "seed_capsule_hash": capsule_hash,
            "pending_provider": initial["provider"],
        }
    if names != ADVANCED_FILES or depth == MAX_HOPS:
        raise ValueError("unexpected or too deep project flow inventory")
    prior = _verify(root / "previous", depth + 1)
    if prior["hops"] >= MAX_HOPS:
        raise ValueError("project hop limit exceeded")
    prior_env, prior_report, prior_request = verify_prepared(prior["pending"])
    accepted_env, loss = verify_accepted(root / "accepted")
    # Prove accepted request and source are exactly the preceding immutable
    # pending request, instead of a fabricated unrelated conversation.
    for name, before in (("source.owlpack", "source.owlpack"),
                         ("request.json", "request.json")):
        if (_read(root / "accepted" / name, 16 * 1024 * 1024)
                != _read(prior["pending"] / before, 16 * 1024 * 1024)):
            raise ValueError("accepted response is unrelated to prior request")
    if (loss["provider"] != prior_report["provider"]
            or not accepted_env["messages"][0]["content"].startswith(prior["original_text"])
            or accepted_env["tool_events"] or accepted_env["attachments"]):
        raise ValueError("source project context or tool-state boundary lost")
    next_env, next_report, next_request = verify_prepared(root / "next-request")
    if next_env != accepted_env:
        raise ValueError("next provider request does not use accepted context")
    if prior["original_text"] not in _request_text(next_request):
        raise ValueError("original source project not present in next request")
    if (len(next_env["messages"]) != len(prior_env["messages"]) +
            (1 if prior_env["messages"][-1]["role"] == "user" else 2)):
        raise ValueError("unexpected response continuation length")

    receipt_bytes = _read(root / "receipt.json", 16384)
    receipt = _decode(receipt_bytes)
    ready = _decode(_read(root / "READY.json", 4096))
    if (not isinstance(receipt, dict) or set(receipt) != {
        "schema", "completed_hops", "source_capsule_sha256",
        "previous_ready_sha256", "accepted_ready_sha256", "next_ready_sha256",
        "source_provider", "next_provider", "next_model", "response_text_sha256",
        "model_calls_by_owl", "tool_replays_by_owl", "provider_origin_authenticated",
        "native_agent_resumed"
    } or receipt["schema"] != SCHEMA
            or receipt["completed_hops"] != prior["hops"] + 1
            or receipt["source_capsule_sha256"] != prior["seed_capsule_hash"]
            or receipt["previous_ready_sha256"] != digest(_read(root / "previous" / "READY.json", 4096))
            or receipt["accepted_ready_sha256"] != digest(_read(root / "accepted" / "READY.json", 4096))
            or receipt["next_ready_sha256"] != digest(_read(root / "next-request" / "READY.json", 4096))
            or receipt["source_provider"] != prior_report["provider"]
            or receipt["next_provider"] != next_report["provider"]
            or receipt["next_model"] != next_report["model"]
            or receipt["response_text_sha256"] != digest(next_env["messages"][-1]["content"].encode("utf-8"))
            or receipt["model_calls_by_owl"] != 0
            or receipt["tool_replays_by_owl"] != 0
            or receipt["provider_origin_authenticated"] is not False
            or receipt["native_agent_resumed"] is not False
            or ready != {"schema": SCHEMA, "receipt_sha256": digest(receipt_bytes),
                         "network_permitted": False}):
        raise ValueError("project flow receipt does not match file evidence")
    return {
        "pending": root / "next-request",
        "hops": prior["hops"] + 1,
        "original_text": prior["original_text"],
        "seed_capsule_hash": prior["seed_capsule_hash"],
        "pending_provider": next_report["provider"],
    }


def verify_flow(path):
    verified = _verify(path)
    return {
        "status": "VERIFIED_OFFLINE_PROJECT_FLOW",
        "completed_hops": verified["hops"],
        "next_provider": verified["pending_provider"],
        "source_capsule_sha256": verified["seed_capsule_hash"],
        "model_calls_by_owl": 0,
        "tools_replayed": False,
        "native_agent_resumed": False,
        "provider_origin_authenticated": False,
    }


def advance_flow(previous, response_json, destination, next_provider, next_model,
                 *, allow_reasoning_loss=False):
    if next_provider not in PROVIDERS or not isinstance(next_model, str) or not 1 <= len(next_model) <= 200:
        raise ValueError("invalid next provider/model")
    state = _verify(previous)
    if state["hops"] >= MAX_HOPS:
        raise ValueError("max project flow hops reached")
    response = Path(response_json)
    _read(response, 128 * 1024)  # explicitly supplied, no implicit fetch
    parent = _directory(Path(destination).absolute().parent)
    target = parent / Path(destination).name
    if target.exists() or target.is_symlink():
        raise FileExistsError("next flow destination already exists")
    stage = Path(tempfile.mkdtemp(prefix=".owl-project-flow-", dir=parent))
    os.chmod(stage, 0o700)
    success = False
    try:
        shutil.copytree(_directory(previous), stage / "previous", symlinks=True)
        copied = _verify(stage / "previous")  # reject any source-copy drift
        accept(copied["pending"], response, stage / "accepted",
               allow_reasoning_loss=allow_reasoning_loss)
        env, loss = verify_accepted(stage / "accepted")
        prepare(stage / "accepted" / "context.owlpack", next_provider, next_model,
                stage / "next-request", max_output_tokens=512)
        _, future, _ = verify_prepared(stage / "next-request")
        previous_provider = verify_prepared(copied["pending"])[1]["provider"]
        receipt = {
            "schema": SCHEMA,
            "completed_hops": copied["hops"] + 1,
            "source_capsule_sha256": copied["seed_capsule_hash"],
            "previous_ready_sha256": digest(_read(stage / "previous" / "READY.json", 4096)),
            "accepted_ready_sha256": digest(_read(stage / "accepted" / "READY.json", 4096)),
            "next_ready_sha256": digest(_read(stage / "next-request" / "READY.json", 4096)),
            "source_provider": previous_provider,
            "next_provider": future["provider"],
            "next_model": future["model"],
            "response_text_sha256": digest(env["messages"][-1]["content"].encode("utf-8")),
            "model_calls_by_owl": 0, "tool_replays_by_owl": 0,
            "provider_origin_authenticated": False,
            "native_agent_resumed": False,
        }
        raw = canonical(receipt)
        (stage / "receipt.json").write_bytes(raw)
        (stage / "receipt.json").chmod(0o600)
        (stage / "READY.json").write_bytes(canonical({
            "schema": SCHEMA, "receipt_sha256": digest(raw),
            "network_permitted": False,
        }))
        (stage / "READY.json").chmod(0o600)
        verify_flow(stage)
        if target.exists() or target.is_symlink():
            raise FileExistsError("destination appeared while staging")
        os.rename(stage, target)
        success = True
        return verify_flow(target)
    finally:
        if not success:
            shutil.rmtree(stage)


def main():
    p = argparse.ArgumentParser(prog="owl-project-flow",
                                description="Offline project handoff with immutable evidence")
    sub = p.add_subparsers(dest="action", required=True)
    next_cmd = sub.add_parser("next")
    next_cmd.add_argument("previous_project_flow")
    next_cmd.add_argument("supplied_response_json")
    next_cmd.add_argument("new_output_directory")
    next_cmd.add_argument("--provider", required=True, choices=sorted(PROVIDERS))
    next_cmd.add_argument("--model", required=True)
    next_cmd.add_argument("--allow-reasoning-loss", action="store_true")
    check = sub.add_parser("verify")
    check.add_argument("project_flow")
    args = p.parse_args()
    if args.action == "verify":
        result = verify_flow(args.project_flow)
    else:
        result = advance_flow(args.previous_project_flow,
                              args.supplied_response_json,
                              args.new_output_directory,
                              args.provider, args.model,
                              allow_reasoning_loss=args.allow_reasoning_loss)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
