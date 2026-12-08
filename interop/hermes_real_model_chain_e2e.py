"""Real two-model OWL artifact -> actual isolated Hermes agent -> OWL.

The first two providers were real, but the NEW Hermes model turn is served by
a localhost-only scripted test provider. No external Hermes inference or tools.
The source is verified against a fixed, wholly synthetic OWL seed.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from interop.independent_consumer import consume
from workledger.assets import pack_bundle, unpack_bundle
from workledger.portable import digest
from workledger.openrouter_two_model_chain import verify_saved
from workledger.hermes_bridge import (
    STAGING_APPROVAL, import_to_hermes_session_db, prepare_hermes_import,
)
from workledger.hermes_export import export_hermes_text_projection

REPLY = "OWL_HERMES_REPLAY_AFTER_TWO_REAL_MODELS_OK"
NEXT = "Continue this synthetic review; give one additional edge-case test."


def _as_plain(messages):
    return [{"role": item["role"], "content": item["content"]}
            for item in messages]


def _contains_exact_visible_text(request, needle):
    """Read native HTTP message content, not JSON-escaped representation."""
    messages = request.get("messages") if isinstance(request, dict) else None
    if not isinstance(messages, list) or not isinstance(needle, str) or not needle:
        return False
    for item in messages:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = "".join(part.get("text", "") for part in content
                           if isinstance(part, dict)
                           and isinstance(part.get("text"), str))
        else:
            continue
        if needle in text:
            return True
    return False


def validate_synthetic_source(evidence_directory):
    """Fail closed before importing or starting the native Hermes runtime."""
    evidence = Path(evidence_directory)
    confirmed = verify_saved(evidence)
    if confirmed["continued_messages"] != 6 or confirmed["source_messages"] != 2:
        raise ValueError("real-model proof was not a complete six-turn transcript")
    source = evidence/"second"/"returned.owlpack"
    source_envelope, assets, _ = unpack_bundle(source)
    if (assets or source_envelope["tool_events"] or
            source_envelope["attachments"] or
            len(source_envelope["messages"]) != 6):
        raise ValueError("untrusted media or tool state in real-provider archive")
    first_response = source_envelope["messages"][3]["content"]
    second_response = source_envelope["messages"][5]["content"]
    if not first_response.strip() or not second_response.strip():
        raise ValueError("empty real provider response")
    return source, source_envelope, first_response, second_response


def run(evidence_directory):
    source, source_envelope, first_response, second_response = (
        validate_synthetic_source(evidence_directory))

    from tests.fakes.fake_llm_provider import FakeLLMServer, Text, write_hermes_home
    from hermes_state import SessionDB
    from hermes_cli.oneshot import _load_resume_target
    from run_agent import AIAgent

    with tempfile.TemporaryDirectory(prefix="owl-two-model-to-hermes-") as temp:
        root = Path(temp)/"owl-hermes-staging"
        workspace = root/"workspace"
        workspace.mkdir(parents=True)
        hermes_home = root/"hermes-home"
        plan = prepare_hermes_import(
            source_envelope, cwd=str(workspace), profile="owl-staging",
            archive_sha256=digest(source.read_bytes()),
        )
        original_file = root/"source.owlpack"
        original_file.write_bytes(source.read_bytes())
        original_file.chmod(0o600)

        with FakeLLMServer([Text(REPLY)], default_text=REPLY,
                           aux=lambda _req: Text(REPLY)) as server:
            write_hermes_home(
                hermes_home, server.base_url, api_key="sk-fake-e2e",
                extra_config="background_review:\n  enabled: false\n")
            os.environ["HERMES_HOME"] = str(hermes_home)
            os.environ["HOME"] = str(hermes_home)
            os.environ["OPENAI_API_KEY"] = "sk-fake-e2e"

            db = SessionDB(db_path=root/"state.db")
            try:
                saved = import_to_hermes_session_db(
                    db, plan, staging_approval=STAGING_APPROVAL)
                if saved["messages_verified"] != 6:
                    raise ValueError("Hermes import truncated real model replies")
                sid, history, session_meta = _load_resume_target(
                    db, saved["session_id"])
                if (sid != saved["session_id"] or session_meta is None or
                        _as_plain(history) != source_envelope["messages"]):
                    raise ValueError("Hermes runtime cannot restore real model history")

                agent = AIAgent(
                    provider="custom", api_mode="chat_completions",
                    base_url=server.base_url, api_key="sk-fake-e2e",
                    model="fake-model", session_db=db, session_id=sid,
                    quiet_mode=True, platform="cli", enabled_toolsets=[],
                    skip_context_files=True, skip_memory=True,
                    skip_background_review=True, max_iterations=2,
                    cwd=str(workspace),
                )
                try:
                    result = agent.run_conversation(
                        NEXT, conversation_history=history,
                        task_id="owl-two-real-models-hermes-loopback")
                    if result.get("final_response") != REPLY:
                        raise ValueError("Hermes real runtime did not return mock answer")
                finally:
                    agent.close()

                requests = [entry for entry in server.requests
                            if entry.get("path", "").endswith("/chat/completions")]
                if not requests:
                    raise ValueError("Hermes agent did not call its model transport")
                body = requests[0]["body"]
                if not all(_contains_exact_visible_text(body, item) for item in (
                        first_response, second_response, NEXT)):
                    raise ValueError("Hermes omitted a verified provider turn from context")
                if not all(entry["path"].startswith("/v1/") for entry in requests):
                    raise ValueError("unexpected Hermes model HTTP endpoint")

                projected = export_hermes_text_projection(db, plan, sid)
                generated = projected["envelope"]
                if (generated["messages"][:6] != source_envelope["messages"] or
                        generated["messages"][-1] !=
                        {"role": "assistant", "content": REPLY}):
                    raise ValueError("Hermes to OWL lost original model history")
                returned_file = root/"hermes-return.owlpack"
                pack_bundle(generated, {}, returned_file)
                if consume(returned_file)["envelope"] != generated:
                    raise ValueError("independent consumer rejected Hermes return")

                # A second process must be able to re-export from the native
                # Hermes DB. No changes to production app state are allowed.
                cli_export = root/"hermes-cli-return.owlpack"
                command = [
                    sys.executable, "-m", "workledger.hermes_cli",
                    "export-staging", str(original_file),
                    "--staging-root", str(root),
                    "--session-id", sid, "--output", str(cli_export),
                ]
                child = subprocess.run(
                    command, check=True, capture_output=True, text=True,
                    env=os.environ.copy())
                cli_receipt = json.loads(child.stdout)
                if (consume(cli_export)["envelope"] != generated or
                        cli_receipt["real_model_calls"] != 0):
                    raise ValueError("cross-process Hermes export mismatch")
                if any(x.get("body", {}).get("tool_calls") for x in requests):
                    raise ValueError("unauthorized tool calls in Hermes replay")

                output = {
                    "status": "REAL_PROVIDER_CHAIN_TO_NATIVE_HERMES_LOOPBACK_VERIFIED",
                    "real_openrouter_provider_calls_in_source": 2,
                    "source_model_messages": 6,
                    "hermes_final_messages": len(generated["messages"]),
                    "native_hermes_agent_executed": True,
                    "hermes_model_calls_to_loopback": len(requests),
                    "external_model_calls_in_hermes": 0,
                    "tools_executed_in_hermes": 0,
                    "production_db_touched": False,
                    "private_chat_imported": False,
                    "native_claude_or_codex_state_resumed": False,
                }
                print(json.dumps(output, sort_keys=True))
                return output
            finally:
                db.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: hermes_real_model_chain_e2e.py VERIFIED_SYNTHETIC_EVIDENCE_DIR")
    run(sys.argv[1])
