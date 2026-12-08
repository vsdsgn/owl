"""Independent, offline acceptance of one real-model project artifact chain.

Fixed, synthetic Pocket Tasks pilot; no provider calls and no external writes.
The receipt verifies local evidence consistency, NOT vendor identity or native
session migration. Do not use this as an arbitrary-project verifier.
"""
import argparse
import json
import math
import os
import stat
from pathlib import Path

from .assets import unpack_bundle
from .openrouter_two_model_chain import MODELS, verify_saved
from .portable import digest
from .workspace_patch_receipt import verify_result

SOURCE_FILES = frozenset({
    "CLAUDE.md", "README.md", "artifacts/claude_seed.json",
    "artifacts/gemini_spec.md", "artifacts/gpt_review.md",
    "artifacts/provenance.json",
})
NEW_FILE = "artifacts/claude_resolution.json"
MAX_TEXT = 32 * 1024


def _safe_root(path):
    root = Path(path).absolute()
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("pilot root must be a real directory")
    return root


def _bytes(root, relative, limit=MAX_TEXT):
    current = root
    parts = relative.split("/")
    for part in parts[:-1]:
        current = current / part
        if not stat.S_ISDIR(current.lstat().st_mode):
            raise ValueError("symlinked or non-directory component")
    path = current / parts[-1]
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > limit:
        raise ValueError("unsafe or oversized evidence file")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        with os.fdopen(fd, "rb", closefd=False) as f:
            value = f.read(limit + 1)
    finally:
        os.close(fd)
    if len(value) > limit:
        raise ValueError("oversized evidence file")
    return value


def _json(root, relative):
    return json.loads(_bytes(root, relative))


def _tree(root):
    result = set()
    for base, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            p = Path(base) / name
            mode = p.lstat().st_mode
            if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError("unsafe project path")
        result.update((Path(base) / file).relative_to(root).as_posix()
                      for file in files)
    return result


def verify_pilot(pilot_path):
    root = _safe_root(pilot_path)
    source = _safe_root(root / "source-project")
    target = _safe_root(root / "claude-recipient")
    evidence = _safe_root(root / "evidence")

    if _tree(source) != SOURCE_FILES or _tree(target) != SOURCE_FILES | {NEW_FILE}:
        raise ValueError("unexpected project file inventory")
    before = {}
    for name in SOURCE_FILES:
        a = _bytes(source, name)
        b = _bytes(target, name)
        if a != b:
            raise ValueError("original project file was modified: " + name)
        before[name] = a

    chain = verify_saved(evidence / "gemini-gpt")
    if (chain["status"] != "VERIFIED_TWO_REAL_MODEL_TEXT_HANDOFF_EVIDENCE"
            or chain["models"] != list(MODELS)
            or chain["paid_provider_calls_reported"] != 2):
        raise ValueError("unexpected provider chain evidence")
    provenance = json.loads(before["artifacts/provenance.json"])
    seed = json.loads(before["artifacts/claude_seed.json"])
    if (provenance.get("schema") != "owl-cross-model-fixture-1"
            or provenance.get("synthetic_only") is not True
            or provenance.get("source_claude_seed_sent_to_gemini") is not False
            or provenance.get("source_claude_artifact_sha256")
               != digest(before["artifacts/claude_seed.json"])
            or provenance.get("gemini_model") != MODELS[0]
            or provenance.get("gpt_model") != MODELS[1]
            or provenance.get("reported_chain_cost_usd")
               != chain["provider_cost_reported_usd"]
            or provenance.get("visible_message_count") != chain["continued_messages"]):
        raise ValueError("project provenance differs from verified model chain")

    filenames = (("source.owlpack", "source_owlpack"),
                 ("first/returned.owlpack", "gemini_returned_owlpack"),
                 ("second/returned.owlpack", "gpt_returned_owlpack"))
    hashes = provenance.get("model_chain_evidence_sha256")
    if not isinstance(hashes, dict) or set(hashes) != {key for _, key in filenames}:
        raise ValueError("missing upstream archive evidence")
    for name, key in filenames:
        path = evidence / "gemini-gpt" / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 100_000:
            raise ValueError("unsafe OWL archive path")
        if digest(path.read_bytes()) != hashes[key]:
            raise ValueError("upstream archive hash mismatch")

    # Archival markdown gains exactly one final LF. This transformation is
    # explicitly tested rather than misreported as byte-for-byte equality.
    for stage, filename in (("first", "gemini_spec.md"),
                             ("second", "gpt_review.md")):
        envelope, assets, _ = unpack_bundle(
            evidence / "gemini-gpt" / stage / "returned.owlpack")
        answer = envelope["messages"][-1]["content"]
        if (assets or envelope["tool_events"] or envelope["attachments"]
                or before["artifacts/" + filename] != answer.encode("utf-8") + b"\n"):
            raise ValueError("unaccounted model text-to-markdown conversion")

    witness_dir = evidence / "after-claude-review-verified"
    witness = verify_result(witness_dir)
    if (witness["status"] != "VERIFIED_WORKSPACE_FILE_HANDOFF"
            or any(witness[key] != value for key, value in
                   (("files", 5), ("created", 1), ("modified", 0),
                    ("deleted", 0), ("unchanged", 4)))):
        raise ValueError("unexpected Claude file change set")
    receipt = _json(witness_dir, "manifest.json")
    changes = {entry["path"]: entry for entry in receipt["changes"]}
    if set(changes) != SOURCE_FILES - {"CLAUDE.md", "README.md"} | {NEW_FILE}:
        raise ValueError("workspace allowlist differs from expected pilot")
    for name, entry in changes.items():
        current = _bytes(target, name)
        if entry["after"]["sha256"] != digest(current):
            raise ValueError("workspace file no longer matches witness")
        if entry["status"] != ("created" if name == NEW_FILE else "unchanged"):
            raise ValueError("unexpected workspace modification status")

    result = _json(target, NEW_FILE)
    if (not isinstance(seed.get("acceptance"), list)
            or not seed["acceptance"]
            or result.get("project") != seed.get("project")
            or result.get("preserved_requirements") != seed["acceptance"]
            or not isinstance(result.get("resolved_design"), str)
            or not result["resolved_design"].strip()
            or not isinstance(result.get("review_of_gpt"), str)
            or not result["review_of_gpt"].strip()
            or not isinstance(result.get("regression_tests"), list)
            or len(result["regression_tests"]) != 2
            or any(not isinstance(case, dict) or
                   not isinstance(case.get("case"), str) or
                   not isinstance(case.get("expected"), str)
                   for case in result["regression_tests"])):
        raise ValueError("Claude artifact schema or requirements changed")
    claude = _json(evidence, "claude-continuation-response.json")
    cost = claude.get("total_cost_usd")
    if (claude.get("type") != "result" or claude.get("is_error") is not False
            or claude.get("stop_reason") != "end_turn"
            or type(cost) not in (int, float) or not math.isfinite(cost)
            or not 0 <= cost <= 0.05
            or type(claude.get("num_turns")) is not int
            or not 1 <= claude["num_turns"] <= 20
            or NEW_FILE not in claude.get("result", "")):
        raise ValueError("Claude CLI completion evidence is missing")

    return {
        "status": "VERIFIED_REAL_MODEL_PROJECT_ARTIFACT_HANDOFF",
        "models": [*MODELS, "claude-cli"],
        "reported_model_cost_usd": round(chain["provider_cost_reported_usd"] + cost, 8),
        "verified_source_files_unchanged": len(SOURCE_FILES),
        "verified_created_files": 1,
        "verified_project_requirements": len(seed["acceptance"]),
        "unaccounted_file_changes": 0,
        "markdown_newline_normalization": "exactly_one_lf_appended",
        "source_claude_seed_sent_to_gemini": False,
        "vendor_origin_cryptographically_verified": False,
        "native_agent_or_account_migrated": False,
        "tool_execution_transferred": False,
        "network_calls_during_verification": 0,
    }


def main():
    p = argparse.ArgumentParser(description="Verify Pocket Tasks live-model pilot evidence offline")
    p.add_argument("pilot_root")
    args = p.parse_args()
    print(json.dumps(verify_pilot(args.pilot_root), sort_keys=True))


if __name__ == "__main__":
    main()
