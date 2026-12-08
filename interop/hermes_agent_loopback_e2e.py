"""Real Hermes v0.21.6 agent loop against a local fake LLM after OWL import.

The Hermes agent and provider HTTP transport are genuine; the provider output
is scripted and only served from 127.0.0.1. The test uses a disposable SQLite
database. No real API keys, model charges, tools, SSH, VPS or Telegram sessions.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from interop.independent_consumer import consume
from workledger.assets import pack_bundle
from workledger.hermes_export import export_hermes_text_projection
from workledger.hermes_bridge import (
    STAGING_APPROVAL, import_to_hermes_session_db, prepare_hermes_import
)


CANARY = "OWL_IMPORTED_CONTEXT_7A"
REPLY = "OWL_HERMES_NATIVE_AGENT_RESUMED_WITH_CANARY_7A"


def synthetic_envelope():
    return {
        "schema": "owl-context-envelope-1",
        "goal": "Continue a synthetic imported task in Hermes",
        "source": "owl-loopback-test",
        "messages": [
            {"role": "user", "content": "Remember this synthetic marker: " + CANARY},
            {"role": "assistant", "content": "The marker is " + CANARY},
            {"role": "user", "content": "Use this marker in the next response"},
        ],
        "tool_events": [], "attachments": [],
    }


def _as_plain(messages):
    return [{"role": item["role"], "content": item["content"]} for item in messages]


def run():
    # A genuine upstream test provider. All POSTs go to its local port; no
    # external model is ever contacted. All payloads are synthetic.
    from tests.fakes.fake_llm_provider import (
        FakeLLMServer, Text, write_hermes_home
    )
    from hermes_state import SessionDB
    from hermes_cli.oneshot import _load_resume_target
    from run_agent import AIAgent

    with tempfile.TemporaryDirectory(prefix="owl-hermes-agent-loopback-") as td:
        root = Path(td) / "owl-hermes-staging"
        workspace = root / "workspace"
        workspace.mkdir(parents=True)
        home = root / "hermes-home"
        env = synthetic_envelope()
        plan = prepare_hermes_import(env, cwd=str(workspace), profile="owl-staging")
        original_archive = root / "original.owlpack"
        pack_bundle(env, {}, original_archive)

        with FakeLLMServer([Text(REPLY)], default_text=REPLY,
                           aux=lambda _request: Text(REPLY)) as server:
            write_hermes_home(home, server.base_url, api_key="sk-fake-e2e",
                              extra_config=(
                                  "background_review:\n  enabled: false\n"
                              ))
            # Upstream's helper already defines agent/api_max_retries. Duplicate
            # YAML keys make Hermes silently fall back to defaults, weakening CI.
            from ruamel.yaml import YAML
            config = YAML(typ="safe").load((home / "config.yaml").read_text())
            assert config["agent"]["api_max_retries"] == 1
            assert config["model"]["base_url"] == server.base_url
            os.environ["HERMES_HOME"] = str(home)
            os.environ["HOME"] = str(home)
            os.environ["OPENAI_API_KEY"] = "sk-fake-e2e"

            db_path = root / "state.db"
            db = SessionDB(db_path=db_path)
            try:
                receipt = import_to_hermes_session_db(
                    db, plan, staging_approval=STAGING_APPROVAL
                )
                sid, history, session_meta = _load_resume_target(
                    db, receipt["session_id"]
                )
                assert sid == receipt["session_id"], "Hermes resumed wrong session"
                assert session_meta is not None
                assert _as_plain(history) == plan["messages"], "history not restored"

                # Run the REAL Hermes conversation engine over restored history.
                # No tool definitions are enabled. Even if a test fixture emits
                # an unintended tool call, no capability is authorized here.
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
                        "Complete the imported synthetic task; reply with the marker",
                        conversation_history=history,
                        task_id="owl-loopback-resume",
                    )
                    assert result.get("final_response") == REPLY, (
                        "Hermes did not produce the local scripted response"
                    )
                finally:
                    agent.close()

                # Inspect the *actual* HTTP request Hermes sent to the fake
                # OpenAI-shaped provider. It must contain the imported context.
                requests = [item for item in server.requests
                            if item.get("path", "").endswith("/chat/completions")]
                assert requests, "Hermes never called the HTTP transport"
                body = requests[0]["body"]
                actual_messages = body.get("messages", [])
                flat = json.dumps(actual_messages, ensure_ascii=False)
                assert CANARY in flat, "imported history absent from HTTP request"
                assert "Complete the imported synthetic task" in flat, (
                    "fresh continuation prompt absent from HTTP request"
                )
                assert all(item["path"].startswith("/v1/") for item in requests), (
                    "unexpected HTTP endpoint"
                )

                stored = db.get_messages_as_conversation(sid)
                persisted = json.dumps(stored, ensure_ascii=False)
                assert REPLY in persisted, "real Hermes response not persisted"
                assert CANARY in persisted, "imported context lost after turn"
                assert db.get_session(sid) is not None, "Hermes session missing"
                # Re-export the real resumed Hermes transcript as a new OWL
                # package. Both OWL consumers independently verify its text.
                projection = export_hermes_text_projection(db, plan, sid)
                assert projection["envelope"]["goal"] == env["goal"]
                assert projection["envelope"]["messages"][:3] == env["messages"]
                assert projection["envelope"]["messages"][-1]["content"] == REPLY
                assert projection["receipt"]["projection"] == "hermes-text-only-lossy-metadata"
                returned = root / "hermes-return.owlpack"
                pack_bundle(projection["envelope"], {}, returned)
                reloaded = consume(returned)
                assert reloaded["envelope"] == projection["envelope"]
                assert not reloaded["tool_replay_permitted"]

                # CLI export is a separate process and uses read-only Hermes
                # state. It must create a new archive without overwriting it.
                cli_returned = root / "cli-return.owlpack"
                command = [
                    sys.executable, "-m", "workledger.hermes_cli",
                    "export-staging", str(original_archive),
                    "--staging-root", str(root),
                    "--session-id", sid, "--output", str(cli_returned),
                ]
                child = subprocess.run(
                    command, check=True, capture_output=True, text=True,
                    env=os.environ.copy(),
                )
                exported_receipt = json.loads(child.stdout)
                assert exported_receipt["projection"] == "hermes-text-only-lossy-metadata"
                assert consume(cli_returned)["envelope"] == projection["envelope"]
                duplicate = subprocess.run(
                    command, check=False, capture_output=True, text=True,
                    env=os.environ.copy(),
                )
                assert duplicate.returncode != 0, "CLI overwrote exported OWL"
                assert consume(cli_returned)["envelope"] == projection["envelope"]
                assert not any(item.get("body", {}).get("tool_calls")
                               for item in requests), "unexpected tool invocation"

                print("HERMES_OWL_LOOPBACK_TURN_PASS")
                print(json.dumps({
                    "native_hermes_turn_executed": True,
                    "native_imported_session_resumed": True,
                    "imported_context_sent_to_http_transport": True,
                    "new_response_persisted": True,
                    "hermes_to_owl_return_bundle_verified": True,
                    "separate_process_hermes_export_cli_verified": True,
                    "projected_metadata_loss_disclosed": True,
                    "http_requests_to_loopback": len(requests),
                    "external_model_calls": 0,
                    "live_production_db_touched": False,
                    "tools_executed": 0,
                }, sort_keys=True))
            finally:
                db.close()


if __name__ == "__main__":
    run()
