"""Conservative OWL -> native Hermes SessionDB foreign-history bridge.

Targets NousResearch/hermes-agent v0.21.6's public SessionDB method:
    import_foreign_history(origin, messages, *, title, cwd, profile)

This is a *session-history* import, NOT an agent turn or live session takeover.
A call requires an explicit staging-only opt-in and a caller-provided DB instance.
This module never opens a database, invokes Hermes models, reads credentials or
executes opaque tool records. No production Asya/Hermes state is modified.
"""
from copy import deepcopy
from pathlib import Path

from .envelope import validate_envelope
from .portable import canonical, digest

MAX_MESSAGES = 512
MAX_TEXT_BYTES = 512 * 1024
MAX_IMPORT_BYTES = 1024 * 1024
STAGING_APPROVAL = "I_UNDERSTAND_THIS_WRITES_ONLY_TO_MY_ISOLATED_HERMES_TEST_DB"


def prepare_hermes_import(envelope, *, cwd, profile="owl-staging",
                          archive_sha256=None):
    """Build a deterministic, inert Hermes-native foreign-import plan.

    The source archive identifier is a *digest*, never a URL or filesystem path
    in the Hermes metadata. Any lossy conversion fails rather than truncates.
    """
    validate_envelope(envelope)
    if not isinstance(cwd, str) or not Path(cwd).is_absolute():
        raise ValueError("an explicit absolute staging cwd is required")
    if not isinstance(profile, str) or not profile.startswith("owl-") or not 1 <= len(profile) <= 64:
        raise ValueError("an isolated owl-* Hermes profile is required")
    if archive_sha256 is not None and (
        not isinstance(archive_sha256, str) or len(archive_sha256) != 64 or
        any(c not in "0123456789abcdef" for c in archive_sha256)
    ):
        raise ValueError("invalid archive digest")
    if envelope["attachments"] or envelope["tool_events"]:
        raise ValueError("attachments and tool events require separate reviewed adapters")
    original_messages = envelope["messages"]
    if not original_messages or len(original_messages) > MAX_MESSAGES:
        raise ValueError("Hermes native import requires 1..512 messages")
    converted = []
    for item in original_messages:
        if set(item) != {"role", "content"}:
            raise ValueError("opaque message extensions are unsupported by this adapter")
        if item["role"] not in ("user", "assistant"):
            raise ValueError("only user and assistant plain-text turns can be safely imported")
        if not item["content"].strip():
            raise ValueError("empty message is not a portable Hermes turn")
        if len(item["content"].encode("utf-8")) > MAX_TEXT_BYTES:
            raise ValueError("individual message exceeds size limit")
        converted.append({"role": item["role"], "content": item["content"]})
    if len(canonical(converted)) > MAX_IMPORT_BYTES:
        raise ValueError("Hermes import exceeds message budget")
    # Deliberately avoid adding a fabricated user turn. Hermes will restore
    # the exact history; operator must decide whether and when to prompt again.
    identity = digest(canonical(envelope))
    source = archive_sha256 or identity
    return {
        "contract": "owl-hermes-foreign-history-1",
        "origin": {
            "tool": "owl", "foreign_session_id": identity,
            "path": "owl-sha256:" + source,
        },
        "title": "OWL imported task " + identity[:12],
        "cwd": cwd, "profile": profile, "messages": converted,
        "goal": envelope["goal"],
        "source_envelope_sha256": identity,
        "archive_sha256": archive_sha256,
        "model_inference_performed": False,
        "tool_replay_permitted": False,
        "operator_resume_required": True,
    }


def import_to_hermes_session_db(db, plan, *, staging_approval=None):
    """Import using real Hermes SessionDB API, then verify the stored history.

    WARNING: SessionDB is a real writable datastore. The caller is responsible
    for proving its path is a disposable isolated test DB; a production DB MUST
    NOT be passed. We also enforce the staging prefix and an exact approval.
    """
    if staging_approval != STAGING_APPROVAL:
        raise PermissionError("explicit isolated Hermes staging approval required")
    if not isinstance(plan, dict) or plan.get("contract") != "owl-hermes-foreign-history-1":
        raise ValueError("invalid Hermes import plan")
    profile = plan.get("profile")
    if not isinstance(profile, str) or not profile.startswith("owl-") or len(profile) > 64:
        raise ValueError("refuse non-staging Hermes profile")
    expected = plan.get("messages")
    if not isinstance(expected, list) or not 1 <= len(expected) <= MAX_MESSAGES:
        raise ValueError("invalid Hermes history length")
    for message in expected:
        if (not isinstance(message, dict) or set(message) != {"role", "content"} or
                message["role"] not in ("user", "assistant") or
                not isinstance(message["content"], str) or
                not message["content"].strip() or
                len(message["content"].encode("utf-8")) > MAX_TEXT_BYTES):
            raise ValueError("unsafe or lossy Hermes import plan message")
    if len(canonical(expected)) > MAX_IMPORT_BYTES:
        raise ValueError("Hermes import plan exceeds message budget")
    origin = plan.get("origin")
    identity = plan.get("source_envelope_sha256")
    if (not isinstance(origin, dict) or
            set(origin) != {"tool", "foreign_session_id", "path"} or
            not isinstance(identity, str) or len(identity) != 64 or
            any(c not in "0123456789abcdef" for c in identity) or
            origin.get("tool") != "owl" or
            origin.get("foreign_session_id") != identity or
            not isinstance(origin.get("path"), str) or
            not origin["path"].startswith("owl-sha256:") or
            len(origin["path"]) != len("owl-sha256:") + 64 or
            plan.get("title") != "OWL imported task " + identity[:12] or
            not isinstance(plan.get("goal"), str) or
            not plan["goal"].strip()):
        raise ValueError("invalid or tampered Hermes import provenance")
    source_sha = origin["path"][len("owl-sha256:"):]
    if any(c not in "0123456789abcdef" for c in source_sha):
        raise ValueError("invalid Hermes source archive reference")
    if not isinstance(plan.get("cwd"), str) or not Path(plan["cwd"]).is_absolute():
        raise ValueError("absolute staging workspace required")
    db_path = getattr(db, "db_path", None)
    if db_path is None:
        raise PermissionError("a verifiable staging SessionDB path is required")
    db_path = Path(db_path).resolve()
    staging_root = db_path.parent
    # Do not accept the existing live Hermes state.db, regardless of operator
    # intent or environment variables. Only a new named disposable test tree.
    if (staging_root.name != "owl-hermes-staging" or
            db_path.name != "state.db" or
            not Path(plan["cwd"]).resolve().is_relative_to(staging_root) or
            str(staging_root).startswith(("/srv/asya", "/srv/task-os", "/opt/asya", "/root/.hermes"))):
        raise PermissionError("native import is restricted to an isolated staging database")
    if not hasattr(db, "import_foreign_history") or not hasattr(db, "export_session"):
        raise TypeError("expected Hermes SessionDB-compatible API")
    result = db.import_foreign_history(
        deepcopy(plan["origin"]), deepcopy(expected),
        title=plan["title"], cwd=plan["cwd"], profile=plan["profile"],
    )
    if not isinstance(result, dict) or not result.get("session_id"):
        raise RuntimeError("Hermes import returned no session id")
    stored = db.export_session(result["session_id"])
    if not isinstance(stored, dict):
        raise RuntimeError("Hermes could not read back the imported session")
    observed = [
        {"role": row["role"], "content": row["content"]}
        for row in stored.get("messages", [])
    ]
    if observed != expected:
        raise RuntimeError("Hermes stored history does not match OWL source")
    return {
        "session_id": result["session_id"],
        "already_imported": bool(result.get("already_imported")),
        "messages_verified": len(observed),
        "goal_sha256": digest(plan["goal"].encode("utf-8")),
        "model_inference_performed": False,
        "tool_replay_permitted": False,
        "operator_resume_required": True,
    }
