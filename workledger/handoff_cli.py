"""Standalone offline text handoff CLI; no model calls."""
import argparse
import json
import os
import tempfile
from pathlib import Path
from .assets import pack_bundle, unpack_bundle
from .envelope import validate_envelope
from .portable import _decode, canonical
from .vendor_requests import build_request
from .chatgpt_import import import_conversation, audit_conversation, list_conversations


def write_new(path, content):
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        Path(path).unlink(missing_ok=True)
        raise


def pack_new(envelope, destination):
    """Build privately and publish without replacing any existing path."""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, pathname = tempfile.mkstemp(prefix=".owl-handoff-", suffix=".tmp", dir=target.parent)
    os.close(fd)
    temporary = Path(pathname)
    try:
        pack_bundle(envelope, {}, temporary)
        # A hard-link publish fails atomically if the name already exists,
        # including dangling symlinks and competing concurrent writers.
        os.link(temporary, target)
        directory_fd = os.open(target.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        temporary.unlink(missing_ok=True)


def project_text(envelope, assets):
    if assets or envelope["tool_events"] or any(m["role"] == "tool" or "extensions" in m for m in envelope["messages"]):
        raise ValueError("text projection would lose structured context")
    if any(not m["content"].strip() for m in envelope["messages"]):
        raise ValueError("text projection refuses empty turns")
    lines = ["OWL CONTEXT HANDOFF",
             "Source JSON: " + json.dumps(envelope["source"], ensure_ascii=False),
             "Goal JSON: " + json.dumps(envelope["goal"], ensure_ascii=False),
             ""]
    for index, m in enumerate(envelope["messages"], start=1):
        # JSON string quoting prevents an imported message from forging a
        # new [assistant] or [system] header using embedded newlines.
        lines.extend(["Turn " + str(index) + " [" + m["role"] + "]",
                      "text_json: " + json.dumps(m["content"], ensure_ascii=False),
                      ""])
    lines.append("Limitations: text only; no tools, assets, hidden memory or session state.")
    return ("\n".join(lines) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(prog="owl-handoff")
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("pack")
    create.add_argument("input_json")
    create.add_argument("output_owlpack")
    listing = actions.add_parser("list-chatgpt")
    listing.add_argument("conversations_json")
    listing.add_argument("output_json")
    listing.add_argument("--include-titles", action="store_true")
    verify = actions.add_parser("verify-chatgpt-batch")
    verify.add_argument("batch_directory")
    batch = actions.add_parser("batch-chatgpt")
    batch.add_argument("conversations_json")
    batch.add_argument("output_directory")
    batch.add_argument("--goal", default="Continue this imported conversation")
    batch.add_argument("--include-titles", action="store_true")
    batch.add_argument("--include-ids", action="store_true")
    audit = actions.add_parser("audit-chatgpt")
    audit.add_argument("conversations_json")
    audit.add_argument("conversation_id")
    audit.add_argument("output_json")
    importer = actions.add_parser("import-chatgpt")
    importer.add_argument("conversations_json")
    importer.add_argument("conversation_id")
    importer.add_argument("goal")
    importer.add_argument("output_owlpack")
    inspect = actions.add_parser("inspect")
    inspect.add_argument("archive")
    text = actions.add_parser("text")
    text.add_argument("archive")
    text.add_argument("output_txt")
    request = actions.add_parser("request")
    request.add_argument("archive")
    request.add_argument("provider", choices=["openai", "openrouter", "anthropic", "gemini"])
    request.add_argument("model")
    request.add_argument("output_json")
    args = parser.parse_args()
    if args.action == "verify-chatgpt-batch":
        from .chatgpt_batch import verify_batch
        print(json.dumps(verify_batch(args.batch_directory), sort_keys=True))
        return
    if args.action == "batch-chatgpt":
        from .chatgpt_batch import import_batch
        result = import_batch(args.conversations_json, args.output_directory, goal=args.goal,
                              include_titles=args.include_titles, include_ids=args.include_ids)
        print(json.dumps(result, sort_keys=True))
        return
    if args.action in ("import-chatgpt", "audit-chatgpt", "list-chatgpt"):
        with Path(args.conversations_json).open("rb") as stream:
            raw = stream.read(32 * 1024 * 1024 + 1)
        if len(raw) > 32 * 1024 * 1024:
            raise ValueError("export exceeds 32 MiB; split before importing")
        conversations = _decode(raw)
        if args.action == "list-chatgpt":
            report = list_conversations(conversations, include_titles=args.include_titles)
            write_new(args.output_json, canonical(report))
            print(json.dumps({"status": "chatgpt-listed", "count": report["count"], "network_permitted": False}, sort_keys=True))
            return
        if args.action == "audit-chatgpt":
            report = audit_conversation(conversations, args.conversation_id)
            write_new(args.output_json, canonical(report))
            print(json.dumps({"status": "chatgpt-audited", "selected_text_importable": report["selected_text_importable"], "warnings": report["warnings"], "network_permitted": False}, sort_keys=True))
            return
        envelope, report = import_conversation(conversations, args.conversation_id, args.goal)
        pack_new(envelope, args.output_owlpack)
        result = {"status": "chatgpt-imported", "import_report": report}
    elif args.action == "pack":
        with Path(args.input_json).open("rb") as source:
            raw = source.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise ValueError("input too large")
        envelope = validate_envelope(_decode(raw))
        if envelope["attachments"]:
            raise ValueError("use owl-assets for binary attachments")
        pack_new(envelope, args.output_owlpack)
        result = {"status": "packed"}
    else:
        envelope, assets, _ = unpack_bundle(args.archive)
        result = {"status": "verified", "messages": len(envelope["messages"]), "assets": len(assets), "tool_events": len(envelope["tool_events"])}
        if args.action == "text":
            write_new(args.output_txt, project_text(envelope, assets))
            result["status"] = "text-exported"
        if args.action == "request":
            request_json = build_request(envelope, args.provider, args.model)
            write_new(args.output_json, canonical(request_json))
            result["status"] = "request-exported"
    result["network_permitted"] = False
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
