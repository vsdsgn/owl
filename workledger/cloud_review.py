"""Paperclip-free selective, review-first cloud migration packets.

The user explicitly reviews which conversation/activity/task travels to each
recipient. Cloud recipients get encrypted *reference* packets and a truthful
manual route, not native ChatGPT/Claude/Gemini account writes.
"""
import argparse
import json
import os
import shutil
import stat
import tempfile
from pathlib import Path

from .cloud_exports import (
    _cloud_bounded_read, _validate_normalized, _metrics,
    FILE_SUFFIX,
)
from .portable import canonical, _decode, digest
from .secure_backup import seal_bytes, open_bytes, _read_secret, _private_write

REVIEW_SCHEMA = "owl-cloud-review-1"
OUTPUT_SCHEMA = "owl-cloud-reviewed-selection-1"
RECEIPT_SCHEMA = "owl-cloud-routing-receipt-1"
MAX_REVIEW_SIZE = 3 * 1024 * 1024
MAX_RECIPIENTS = 6
TARGETS = {
    "chatgpt-web": {
        "mode": "manual-reference",
        "native_cloud_import": False,
        "native_conversation_restoration": False,
        "manual_action": "Use the official ChatGPT account's supported attachment/reference workflow. OWL packets are not natively importable into ChatGPT projects.",
        "reference": "https://help.openai.com/en/articles/9106926-transfer-exported-conversations-between-chatgpt-accounts",
    },
    "claude-web": {
        "mode": "manual-memory",
        "native_cloud_import": False,
        "native_conversation_restoration": False,
        "manual_action": "Use Claude's official memory import for reviewed memory text. OWL packets cannot recreate existing Claude.ai chats or projects.",
        "reference": "https://support.claude.com/en/articles/12123587-import-and-export-your-memory-from-claude",
    },
    "gemini-web": {
        "mode": "official-manual-zip",
        "native_cloud_import": False,
        "native_conversation_restoration": False,
        "manual_action": "Eligible personal accounts can import ORIGINAL ChatGPT/Claude export ZIPs in Gemini Settings. An OWL encrypted subset is NOT a compatible Gemini import ZIP. Check eligibility/region.",
        "reference": "https://support.google.com/gemini/answer/16868299?hl=en",
    },
    "claude": {
        "mode": "local-context",
        "native_cloud_import": False,
        "native_conversation_restoration": False,
        "manual_action": "Use owl cloud prepare-local on the reviewed .owlcloudsealed to create a Claude Code-compatible local workspace.",
        "reference": None,
    },
    "codex": {
        "mode": "local-context",
        "native_cloud_import": False,
        "native_conversation_restoration": False,
        "manual_action": "Use owl cloud prepare-local on the reviewed .owlcloudsealed to create a Codex local workspace.",
        "reference": None,
    },
    "gemini": {
        "mode": "local-context",
        "native_cloud_import": False,
        "native_conversation_restoration": False,
        "manual_action": "Use owl cloud prepare-local on the reviewed .owlcloudsealed to create a Gemini CLI local workspace.",
        "reference": None,
    },
}


def _targets(items):
    if (not isinstance(items, (list, tuple)) or not 1 <= len(items) <= MAX_RECIPIENTS or
            len(set(items)) != len(items) or any(x not in TARGETS for x in items)):
        raise ValueError("provide 1-6 unique supported recipients")
    return sorted(items)


def _read_cloud(archive, passphrase):
    source = Path(archive).absolute()
    if source.suffix != FILE_SUFFIX:
        raise ValueError("source must be encrypted .owlcloudsealed")
    sealed = _cloud_bounded_read(source)
    data = _validate_normalized(_decode(open_bytes(sealed, passphrase)))
    return data, digest(sealed)


def _opaque(value):
    return digest(value.encode("utf-8"))[:32]


def _object_entries(data, recipients):
    entries = []
    for c in data["conversations"]:
        entries.append({
            "id": _opaque("conversation:" + c["key"]),
            "kind": "conversation", "provider": c["provider"],
            "title": c["title"], "message_count": len(c["messages"]),
            "project_ref": _opaque("project:" + c["project_key"]) if c["project_key"] else None,
            "send_to": [],
        })
    for p in data["projects"]:
        entries.append({
            "id": _opaque("project:" + p["key"]),
            "kind": "project", "provider": p["provider"],
            "title": p["title"], "message_count": 0,
            "project_ref": None, "send_to": [],
        })
    for a in data["activities"]:
        entries.append({
            "id": _opaque("activity:" + a["key"]),
            "kind": "activity", "provider": "gemini",
            "title": "Unlinked Gemini activity", "message_count": len(a["events"]),
            "project_ref": None, "send_to": [],
        })
    ids = [row["id"] for row in entries]
    if len(set(ids)) != len(ids):
        raise ValueError("hashed source object ID collision")
    return sorted(entries, key=lambda x: (x["kind"], x["id"]))


def _task_entries(data):
    tasks = []
    for task in data["task_candidates"]:
        tasks.append({
            "id": _opaque("task:" + task["key"]),
            "conversation_id": _opaque("conversation:" + task["conversation_key"]),
            "text": task["text"],
            "checked_in_source": task["checked_in_source"],
            "approved_for": [],
        })
    if len({x["id"] for x in tasks}) != len(tasks):
        raise ValueError("hashed task IDs must be unique")
    return sorted(tasks, key=lambda x: x["id"])


def _template(data, sealed_digest, recipients):
    return {
        "schema": REVIEW_SCHEMA,
        "source_ciphertext_sha256": sealed_digest,
        "recipients": _targets(recipients),
        "objects": _object_entries(data, recipients),
        "tasks": _task_entries(data),
        "private_review_file_contains_titles_and_tasks": True,
        "default_disclosure": "none",
        "user_review_required": True,
        "cloud_account_import_supported": False,
    }


def _local_json(path, *, maximum=MAX_REVIEW_SIZE):
    source = Path(path).absolute()
    if source.is_symlink() or not stat.S_ISREG(source.lstat().st_mode):
        raise ValueError("review must be an ordinary JSON file")
    if source.stat().st_size > maximum:
        raise ValueError("review file exceeds safety bound")
    return _decode(source.read_bytes())


def create_review(archive, passphrase, targets, destination,
                  *, approve_plaintext_review=False, select_all_for=None,
                  acknowledge_full_disclosure=False):
    if approve_plaintext_review is not True:
        raise ValueError("explicit consent required for plaintext local review file")
    data, sealed_digest = _read_cloud(archive, passphrase)
    plan = _template(data, sealed_digest, targets)
    if select_all_for:
        bulk = _targets(select_all_for)
        if set(bulk) - set(plan["recipients"]):
            raise ValueError("bulk recipients must be included in reviewed recipients")
        if acknowledge_full_disclosure is not True:
            raise ValueError("explicit full-conversation disclosure approval required")
        for row in plan["objects"]:
            row["send_to"] = list(bulk)
        # Source checkbox lines remain unconfirmed task candidates. Selecting
        # all conversations is NEVER consent to create native task objects.
    output = Path(destination).absolute()
    if (output.suffix != ".json" or output.exists() or output.is_symlink() or
            not output.parent.is_dir() or output.parent.is_symlink()):
        raise ValueError("new .json review file required in an ordinary directory")
    encoded = canonical(plan)
    if len(encoded) > MAX_REVIEW_SIZE:
        raise ValueError("plaintext review inventory exceeds 3MiB limit")
    _private_write(output, encoded)
    return {
        "status": "PRIVATE_CLOUD_REVIEW_CREATED",
        "file": str(output),
        "recipients": plan["recipients"],
        "objects": len(plan["objects"]),
        "unconfirmed_tasks": len(plan["tasks"]),
        "selected_objects": sum(bool(x["send_to"]) for x in plan["objects"]),
        "bulk_recipients": _targets(select_all_for) if select_all_for else [],
        "approved_task_candidates": 0,
        "plaintext_review": True,
        "file_permissions": "0600",
        "native_cloud_accounts_changed": False,
        "network_calls": 0,
    }


def _checked_review(data, digest_value, review):
    if not isinstance(review, dict):
        raise ValueError("invalid review plan")
    targets = _targets(review.get("recipients"))
    expected = _template(data, digest_value, targets)
    if set(review) != set(expected):
        raise ValueError("review schema changed")
    for field in expected:
        if field not in ("objects", "tasks") and review[field] != expected[field]:
            raise ValueError("review source/destination metadata changed")
    if len(review["objects"]) != len(expected["objects"]) or len(review["tasks"]) != len(expected["tasks"]):
        raise ValueError("review inventory changed")
    for before, after in zip(expected["objects"], review["objects"]):
        if not isinstance(after, dict) or set(after) != set(before):
            raise ValueError("review object structure changed")
        for k in before:
            if k != "send_to" and before[k] != after[k]:
                raise ValueError("review object provenance changed")
        selected = after["send_to"]
        if (not isinstance(selected, list) or
                any(not isinstance(t, str) for t in selected) or
                len(selected) != len(set(selected)) or
                set(selected) - set(targets)):
            raise ValueError("review object has invalid destinations")
    for before, after in zip(expected["tasks"], review["tasks"]):
        if not isinstance(after, dict) or set(after) != set(before):
            raise ValueError("review task structure changed")
        for k in before:
            if k != "approved_for" and before[k] != after[k]:
                raise ValueError("review task text or origin changed")
        selected = after["approved_for"]
        if (not isinstance(selected, list) or
                any(not isinstance(t, str) for t in selected) or
                len(selected) != len(set(selected)) or
                set(selected) - set(targets)):
            raise ValueError("review task destinations are invalid")
        for target in selected:
            if not any(obj["id"] == after["conversation_id"] and
                       target in obj["send_to"] for obj in review["objects"]):
                raise ValueError("task cannot be approved without its source conversation")
    return targets


def _subset(data, review, target, source_digest):
    selected = {row["id"] for row in review["objects"] if target in row["send_to"]}
    conversations = [x for x in data["conversations"]
                     if _opaque("conversation:" + x["key"]) in selected]
    projects = [x for x in data["projects"]
                if _opaque("project:" + x["key"]) in selected]
    activities = [x for x in data["activities"]
                  if _opaque("activity:" + x["key"]) in selected]
    accepted = {x["id"] for x in review["tasks"] if target in x["approved_for"]}
    tasks = [{**x, "type": "user_reviewed_task_candidate",
              "approved_for_export": True}
             for x in data["task_candidates"]
             if _opaque("task:" + x["key"]) in accepted]
    if not (conversations or projects or activities):
        raise ValueError("recipient has no selected objects: " + target)
    curated = dict(data)
    curated["conversations"] = conversations
    curated["projects"] = projects
    curated["activities"] = activities
    curated["task_candidates"] = tasks
    curated["review_scope"] = {
        "schema": OUTPUT_SCHEMA,
        "source_ciphertext_sha256": source_digest,
        "recipient": target,
        "selected_objects": len(selected),
        "approved_task_candidates": len(tasks),
        "native_cloud_account_imported": False,
        "native_task_objects_created": 0,
        "network_calls": 0,
    }
    _validate_normalized(curated)
    return curated


def _metadata(source_digest, review_bytes, target, curated, output_digest):
    return {
        "schema": RECEIPT_SCHEMA,
        "source_ciphertext_sha256": source_digest,
        "review_sha256": digest(review_bytes),
        "target": target,
        "route": TARGETS[target],
        "encrypted_subset_sha256": output_digest,
        "selected_conversations": len(curated["conversations"]),
        "selected_projects": len(curated["projects"]),
        "selected_activities": len(curated["activities"]),
        "approved_task_candidates": len(curated["task_candidates"]),
        "native_cloud_account_imported": False,
        "native_task_objects_created": 0,
        "paperclip_required": False,
        "network_calls": 0,
    }


def preview_review(archive, passphrase, review_file):
    """Validated no-write, no-text review summary for every destination."""
    data, sealed_digest = _read_cloud(archive, passphrase)
    review = _local_json(review_file)
    recipients = _checked_review(data, sealed_digest, review)
    planned = {}
    for target in recipients:
        chosen = [x for x in review["objects"] if target in x["send_to"]]
        tasks = [x for x in review["tasks"] if target in x["approved_for"]]
        planned[target] = {
            "route_mode": TARGETS[target]["mode"],
            "native_cloud_import_performed": False,
            "selected_conversations": sum(x["kind"] == "conversation" for x in chosen),
            "selected_projects": sum(x["kind"] == "project" for x in chosen),
            "selected_unlinked_activity": sum(x["kind"] == "activity" for x in chosen),
            "approved_task_candidates": len(tasks),
            "has_any_selection": bool(chosen),
            "manual_action_required": TARGETS[target]["mode"] != "local-context",
        }
    return {
        "status": "VALIDATED_CLOUD_REVIEW_DRY_RUN",
        "recipients": recipients,
        "plans": planned,
        "source_loss_report": data["losses"],
        "message_text_disclosed_in_output": False,
        "ready_to_apply": all(v["has_any_selection"] for v in planned.values()),
        "private_review_file_is_plaintext": True,
        "native_cloud_accounts_modified": False,
        "native_task_objects_created": 0,
        "paperclip_required": False,
        "network_calls": 0,
    }


def apply_review(archive, passphrase, review_file, output_dir, *,
                 confirm_reviewed_disclosure=False):
    if confirm_reviewed_disclosure is not True:
        raise ValueError("explicit approved selection confirmation required")
    data, sealed_digest = _read_cloud(archive, passphrase)
    review = _local_json(review_file)
    recipients = _checked_review(data, sealed_digest, review)
    destination = Path(output_dir).absolute()
    if (destination.exists() or destination.is_symlink() or
            not destination.parent.is_dir() or destination.parent.is_symlink()):
        raise FileExistsError("fresh recipient output directory required")
    review_bytes = canonical(review)
    curated = {}
    # Verify every selection before producing any output.
    for target in recipients:
        curated[target] = _subset(data, review, target, sealed_digest)
    # The review file contains sensitive titles/task texts. Do not copy it
    # into the recipient bundle; receipts include only a digest.
    destination.mkdir(mode=0o700)
    success = False
    try:
        for target in recipients:
            encoded = canonical(curated[target])
            secured = seal_bytes(encoded, passphrase)
            p = destination / (target + FILE_SUFFIX)
            _private_write(p, secured)
            if _decode(open_bytes(p.read_bytes(), passphrase)) != curated[target]:
                raise ValueError("reviewed recipient encryption failed")
            receipt = _metadata(sealed_digest, review_bytes, target, curated[target],
                                digest(secured))
            _private_write(destination / (target + ".route.json"), canonical(receipt))
        ready = {
            "schema": RECEIPT_SCHEMA,
            "source_ciphertext_sha256": sealed_digest,
            "review_sha256": digest(review_bytes),
            "targets": recipients,
            "receipts": {
                target: digest((destination / (target + ".route.json")).read_bytes())
                for target in recipients},
            "native_cloud_accounts_modified": False,
            "network_calls": 0,
        }
        _private_write(destination / "READY.json", canonical(ready))
        success = True
        return {
            "status": "ENCRYPTED_REVIEWED_CLOUD_PACKETS_READY",
            "recipients": recipients,
            "encrypted_packets": len(recipients),
            "approved_task_candidates": sum(
                len(curated[t]["task_candidates"]) for t in recipients),
            "native_cloud_accounts_modified": False,
            "native_task_objects_created": 0,
            "paperclip_required": False,
            "network_calls": 0,
            "destination": str(destination),
        }
    finally:
        if not success:
            shutil.rmtree(destination)


def verify_review(archive, passphrase, review_file, output_dir):
    data, sealed_digest = _read_cloud(archive, passphrase)
    review = _local_json(review_file)
    recipients = _checked_review(data, sealed_digest, review)
    root = Path(output_dir).absolute()
    if not root.is_dir() or root.is_symlink():
        raise ValueError("review output directory not found")
    if set(p.name for p in root.iterdir()) != (
            {"READY.json"} | {x + FILE_SUFFIX for x in recipients} |
            {x + ".route.json" for x in recipients}):
        raise ValueError("review output inventory changed")
    review_bytes = canonical(review)
    expected_receipts = {}
    for target in recipients:
        expected = _subset(data, review, target, sealed_digest)
        p = root / (target + FILE_SUFFIX)
        if p.is_symlink():
            raise ValueError("review packet symlink rejected")
        encrypted = _cloud_bounded_read(p)
        actual = _validate_normalized(_decode(open_bytes(encrypted, passphrase)))
        if actual != expected:
            raise ValueError("reviewed content changed in recipient packet")
        metadata = _metadata(sealed_digest, review_bytes, target, expected, digest(encrypted))
        receipt_file = root / (target + ".route.json")
        if receipt_file.is_symlink() or _local_json(receipt_file) != metadata:
            raise ValueError("recipient route receipt changed")
        expected_receipts[target] = digest(receipt_file.read_bytes())
    ready_path = root / "READY.json"
    if ready_path.is_symlink() or _local_json(ready_path) != {
            "schema": RECEIPT_SCHEMA,
            "source_ciphertext_sha256": sealed_digest,
            "review_sha256": digest(review_bytes),
            "targets": recipients,
            "receipts": expected_receipts,
            "native_cloud_accounts_modified": False,
            "network_calls": 0}:
        raise ValueError("review completion receipt changed")
    return {
        "status": "VERIFIED_REVIEWED_CLOUD_PACKETS",
        "recipients": recipients,
        "packets": len(recipients),
        "native_cloud_accounts_imported": 0,
        "native_task_objects_created": 0,
        "network_calls": 0,
        "paperclip_required": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="owl cloud-review")
    commands = parser.add_subparsers(dest="action", required=True)
    routes = commands.add_parser("routes", help="Print supported local and manual destinations")
    preview = commands.add_parser("create", help="Create owner-private editable review JSON")
    preview.add_argument("archive")
    preview.add_argument("--to", choices=sorted(TARGETS), nargs="+", required=True)
    preview.add_argument("--output", required=True)
    preview.add_argument("--acknowledge-plaintext-review", action="store_true")
    preview.add_argument("--select-all-for", choices=sorted(TARGETS), nargs="+",
                         help="Explicitly select all conversations/projects/activities for these recipients")
    preview.add_argument("--acknowledge-full-disclosure", action="store_true")
    preview = commands.add_parser("preview", help="Check per-target selection counts before applying")
    preview.add_argument("archive")
    preview.add_argument("--review", required=True)
    apply = commands.add_parser("apply", help="Create encrypted per-recipient reviewed packets")
    apply.add_argument("archive")
    apply.add_argument("--review", required=True)
    apply.add_argument("--destination", required=True)
    apply.add_argument("--confirm-reviewed-disclosure", action="store_true")
    check = commands.add_parser("verify")
    check.add_argument("archive")
    check.add_argument("--review", required=True)
    check.add_argument("--destination", required=True)
    args = parser.parse_args(argv)
    if args.action == "routes":
        result = {"status": "OWL_CLOUD_DESTINATION_ROUTES",
                  "routes": TARGETS, "network_calls": 0,
                  "native_cloud_account_import_performed": False}
    elif args.action == "create":
        if not args.acknowledge_plaintext_review:
            raise ValueError("explicit --acknowledge-plaintext-review is required")
        if args.select_all_for and not args.acknowledge_full_disclosure:
            raise ValueError("explicit --acknowledge-full-disclosure required")
        result = create_review(
            args.archive, _read_secret(), args.to, args.output,
            approve_plaintext_review=True,
            select_all_for=args.select_all_for,
            acknowledge_full_disclosure=args.acknowledge_full_disclosure)
    elif args.action == "preview":
        result = preview_review(args.archive, _read_secret(), args.review)
    elif args.action == "apply":
        if not args.confirm_reviewed_disclosure:
            raise ValueError("explicit --confirm-reviewed-disclosure required")
        result = apply_review(args.archive, _read_secret(), args.review,
                              args.destination,
                              confirm_reviewed_disclosure=True)
    else:
        result = verify_review(args.archive, _read_secret(), args.review,
                               args.destination)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
