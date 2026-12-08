"""One REAL model turn inside a genuine isolated Hermes agent after OWL import.

Only a fixed synthetic two-model OpenRouter evidence package is accepted.
Hermes uses a loopback *guarded* OpenAI-compatible gateway, NOT an arbitrary
third-party base URL. The gateway will forward at most ONE bounded POST to
OpenRouter (no retry), after validating the exact preserved previous replies.
No tools, code execution, private projects, Asya state or account migration.
"""
import json
import os
import math
import stat
import tempfile
import time
import threading
import subprocess
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from interop.hermes_real_model_chain_e2e import (
    validate_synthetic_source, _as_plain, _contains_exact_visible_text,
)
from interop.independent_consumer import consume
from workledger.assets import pack_bundle, unpack_bundle, MAX_ZIP_BYTES
from workledger.hermes_bridge import (
    STAGING_APPROVAL, import_to_hermes_session_db, prepare_hermes_import,
)
from workledger.hermes_export import export_hermes_text_projection
from workledger.openrouter_probe import (
    KEY_ENDPOINT, INFERENCE_ENDPOINT, https_json,
)
from workledger.openrouter_task_one_shot import validate_key
from workledger.portable import canonical, digest, _decode

def write_private(path, value):
    if isinstance(value, dict):
        value = canonical(value)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                 getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())


MODEL = "google/gemini-3.1-flash-lite"
MAX_INPUT_BYTES = 24 * 1024
MAX_OUTPUT_TOKENS = 200
MAX_PROVIDER_COST = 0.25
NEXT_GOAL = (
    "Continue this entirely synthetic task-list review. Name ONE additional "
    "security regression test in less than 70 words. Do not use any tools."
)
RESULT_SCHEMA = "owl-native-hermes-real-provider-third-turn-1"
RESULT_FILES = frozenset({
    "source.owlpack", "returned.owlpack", "attempt.json",
    "receipt.json", "READY.json",
})


def _plain_content(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        chunks = []
        for part in value:
            if not isinstance(part, dict) or part.get("type") != "text" or (
                not isinstance(part.get("text"), str)
            ):
                raise ValueError("Hermes sent unsupported multimodal part")
            chunks.append(part["text"])
        return "".join(chunks)
    raise ValueError("unsupported Hermes message content")


def guarded_body(hermes_body, prior_first, prior_second):
    if not isinstance(hermes_body, dict) or (
        hermes_body.get("tools") not in (None, [])
        or hermes_body.get("tool_choice") not in (None, "none")
    ):
        raise ValueError("Hermes attempted to enable executable tools")
    messages = hermes_body.get("messages")
    if not isinstance(messages, list) or not 7 <= len(messages) <= 32:
        raise ValueError("Hermes conversation count outside isolated policy")
    if not all(_contains_exact_visible_text(hermes_body, item) for item in (
        prior_first, prior_second, NEXT_GOAL
    )):
        raise ValueError("Hermes omitted an exact earlier model response or the new task")
    cleaned = []
    for item in messages:
        if not isinstance(item, dict) or item.get("role") not in (
            "system", "user", "assistant"
        ):
            raise ValueError("unsupported Hermes message role")
        content = _plain_content(item.get("content"))
        if not content.strip():
            raise ValueError("Hermes empty dialogue message")
        if item["role"] != "system":
            cleaned.append({"role": item["role"], "content": content})
    if not cleaned or cleaned[-1]["role"] != "user":
        raise ValueError("last Hermes turn must be a user request")
    # Do not send Hermes' large proprietary system instructions or session
    # metadata upstream. Send its actual exact user/assistant context turns.
    body = {
        "model": MODEL,
        "messages": [{"role": "system", "content":
                      "Synthetic task-list review. Reply in plain text, under 70 words."}]
                    + cleaned,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "stream": False,
        "tool_choice": "none",
        "reasoning": {"enabled": False},
        "usage": {"include": True},
    }
    if len(canonical(body)) > 16 * 1024:
        raise ValueError("provider request would exceed 16 KiB")
    return body


class ForwardOnce:
    def __init__(self, key, first, second, transport=https_json,
                 evidence_root=None, provider_is_mock=False):
        self.provider_is_mock = provider_is_mock
        self.evidence_root = Path(evidence_root) if evidence_root else None
        self.key = key
        self.first = first
        self.second = second
        self.transport = transport
        self.calls = 0
        self.request_sha256 = None
        self.response_sha256 = None
        self.reported_cost = None
        self.tokens_in = None
        self.tokens_out = None
        self.answer_sha256 = None
        self.error = None
        self._lock = threading.Lock()

    def invoke(self, raw):
        with self._lock:
            # Mark before transport: a timeout/exception must never cause a
            # repeated charge, even if the agent retries internally.
            if self.calls != 0:
                raise ValueError("second provider POST explicitly forbidden")
            self.calls = 1
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("Hermes request too large")
        try:
            request = json.loads(raw)
            body = guarded_body(request, self.first, self.second)
            self.request_sha256 = digest(canonical(body))
            if self.evidence_root is not None:
                write_private(self.evidence_root / "attempt.json", {
                    "schema": RESULT_SCHEMA, "state": "POST_OUTCOME_UNKNOWN",
                    "model": MODEL,
                    "request_sha256": self.request_sha256,
                    "paid_attempts_allowed": 1,
                    "automatic_retry": False,
                    "tool_permissions": False,
                    "private_history_sent": False,
                    "provider_is_mock": self.provider_is_mock,
                })
            response = self.transport("POST", INFERENCE_ENDPOINT, self.key, body)
            if not isinstance(response, dict) or response.get("model") != MODEL:
                raise ValueError("OpenRouter model mismatch or fallback")
            choices = response.get("choices")
            if not isinstance(choices, list) or len(choices) != 1 or (
                choices[0].get("finish_reason") != "stop"
            ):
                raise ValueError("non-final model response")
            message = choices[0].get("message")
            if not isinstance(message, dict) or not isinstance(
                message.get("content"), str
            ) or not message["content"].strip():
                raise ValueError("provider returned no visible answer")
            usage = response.get("usage")
            if not isinstance(usage, dict):
                raise ValueError("missing provider billing data")
            cost = usage.get("cost")
            if type(cost) not in (float, int) or (
                not math.isfinite(cost) or not 0 <= cost <= MAX_PROVIDER_COST
            ):
                raise ValueError("provider-reported cost exceeds threshold")
            for name in ("prompt_tokens", "completion_tokens"):
                if type(usage.get(name)) is not int or usage[name] < 0:
                    raise ValueError("missing token accounting")
            answer = message["content"]
            self.response_sha256 = digest(canonical(response))
            self.reported_cost = cost
            self.tokens_in = usage["prompt_tokens"]
            self.tokens_out = usage["completion_tokens"]
            self.answer_sha256 = digest(answer.encode("utf-8"))
            return {
                "id": "owl-real-hermes-forward",
                "object": "chat.completion",
                "model": MODEL,
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": answer}}],
                "usage": {
                    "prompt_tokens": self.tokens_in,
                    "completion_tokens": self.tokens_out,
                    "total_tokens": self.tokens_in + self.tokens_out,
                },
            }
        except Exception as exc:
            self.error = type(exc).__name__
            raise


class GuardedServer:
    def __init__(self, forward):
        self.forward = forward
        server_forward = forward

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_POST(self):
                if self.headers.get("Authorization") != "Bearer sk-local-guarded-proxy":
                    self.send_error(401, "unauthorized local caller")
                    return
                if self.path != "/v1/chat/completions":
                    self.send_error(404)
                    return
                length = self.headers.get("Content-Length")
                if length is None or not length.isdigit() or int(length) > MAX_INPUT_BYTES:
                    self.send_error(413)
                    return
                raw = self.rfile.read(int(length))
                try:
                    data = server_forward.invoke(raw)
                except Exception:
                    self.send_error(502, "guarded provider call rejected")
                    return
                # Genuine Hermes runs in streaming mode. Translate exactly
                # one already-completed upstream response into a finite,
                # OpenAI-compatible SSE stream. Never stream provider tool data.
                hermes_request = json.loads(raw)
                if hermes_request.get("stream") is True:
                    answer = data["choices"][0]["message"]["content"]
                    def chunk(delta, finish=None):
                        return {
                            "id": data["id"], "object": "chat.completion.chunk",
                            "created": int(time.time()), "model": MODEL,
                            "choices": [{"index": 0, "delta": delta,
                                         "finish_reason": finish}],
                        }
                    chunks = [
                        chunk({"role": "assistant", "content": ""}),
                        chunk({"content": answer}),
                        chunk({}, "stop") | {"usage": data["usage"]},
                    ]
                    encoded = "".join(
                        "data: " + json.dumps(item) + "\n\n"
                        for item in chunks
                    ).encode() + b"data: [DONE]\n\n"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(encoded)
                    self.wfile.flush()
                    self.close_connection = True
                    return
                encoded = json.dumps(data).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)

    @property
    def base_url(self):
        host, port = self.server.server_address
        return "http://" + host + ":" + str(port) + "/v1"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)


def run(evidence_directory, *, key, max_current_key_cap=50,
        transport=https_json, result_directory=None, mock_transport=False):
    if not isinstance(key, str) or not key.startswith("sk-or-"):
        raise ValueError("dedicated OpenRouter API key required")
    source, env, first, second = validate_synthetic_source(evidence_directory)
    # Budget guard must happen before the Hermes worker is initialized.
    prior = validate_key(transport("GET", KEY_ENDPOINT, key))
    if prior["limit_usd"] > max_current_key_cap or (
        prior["remaining_usd"] < 0.01
    ):
        raise ValueError("key exceeds explicitly configured period cap")
    from hermes_state import SessionDB
    from hermes_cli.oneshot import _load_resume_target
    from run_agent import AIAgent
    from tests.fakes.fake_llm_provider import write_hermes_home

    output = Path(result_directory).absolute() if result_directory else None
    if output is not None:
        if output.exists() or output.is_symlink() or not output.parent.is_dir():
            raise ValueError("new local output directory required")
        output.mkdir(mode=0o700, exist_ok=False)
    forward = ForwardOnce(key, first, second, transport=transport,
                          evidence_root=output, provider_is_mock=mock_transport)
    with tempfile.TemporaryDirectory(prefix="owl-hermes-real-provider-") as temp:
        root = Path(temp) / "owl-hermes-staging"
        workspace = root / "workspace"
        workspace.mkdir(parents=True)
        home = root / "hermes-home"
        original = root / "original.owlpack"
        original.write_bytes(source.read_bytes())
        plan = prepare_hermes_import(
            env, cwd=str(workspace), profile="owl-native-real-model",
            archive_sha256=digest(original.read_bytes()),
        )
        with GuardedServer(forward) as guard:
            write_hermes_home(
                home, guard.base_url, api_key="sk-local-guarded-proxy",
                # The fixture already defines an agent: block. Adding a
                # second one makes Hermes reject its YAML and silently fall
                # back to defaults, which can trigger uncontrolled retries.
                extra_config="background_review:\n  enabled: false\n",
            )
            os.environ["HERMES_HOME"] = str(home)
            os.environ["HOME"] = str(home)
            os.environ["OPENAI_API_KEY"] = "sk-local-guarded-proxy"
            db = SessionDB(db_path=root / "state.db")
            try:
                saved = import_to_hermes_session_db(
                    db, plan, staging_approval=STAGING_APPROVAL)
                sid, history, meta = _load_resume_target(db, saved["session_id"])
                if meta is None or _as_plain(history) != env["messages"]:
                    raise ValueError("native Hermes history differs from OWL")
                agent = AIAgent(
                    provider="custom", api_mode="chat_completions",
                    base_url=guard.base_url, api_key="sk-local-guarded-proxy",
                    model=MODEL, session_db=db, session_id=sid,
                    quiet_mode=True, platform="cli", enabled_toolsets=[],
                    skip_context_files=True, skip_memory=True,
                    skip_background_review=True, max_iterations=1,
                    cwd=str(workspace),
                )
                try:
                    result = agent.run_conversation(
                        NEXT_GOAL, conversation_history=history,
                        task_id="owl-live-third-native-agent-turn")
                finally:
                    agent.close()
                if forward.calls != 1 or not forward.answer_sha256:
                    raise ValueError("exactly one real model turn was not completed")
                answer = result.get("final_response")
                if not isinstance(answer, str) or (
                    digest(answer.encode()) != forward.answer_sha256
                ):
                    raise ValueError("Hermes returned a different model reply")
                projected = export_hermes_text_projection(db, plan, sid)
                returned = projected["envelope"]
                if (returned["messages"][:6] != env["messages"] or
                        len(returned["messages"]) != 8 or
                        returned["messages"][-1] != {
                            "role": "assistant", "content": answer,
                        }):
                    raise ValueError("native Hermes OWL export lost a model turn")
                archive = root / "native-real-return.owlpack"
                pack_bundle(returned, {}, archive)
                if consume(archive)["envelope"] != returned:
                    raise ValueError("independent OWL reader rejected native reply")
                # Validate a separate-process export against genuine SessionDB.
                export = root / "separate-export.owlpack"
                safe_child_env = {
                    k: v for k, v in os.environ.items()
                    if k not in ("OWL_OPENROUTER_TEST_KEY", "OPENROUTER_API_KEY",
                                 "ANTHROPIC_API_KEY", "OPENAI_REAL_API_KEY")
                }
                child = subprocess.run([
                    sys.executable, "-m", "workledger.hermes_cli",
                    "export-staging", str(original),
                    "--staging-root", str(root), "--session-id", sid,
                    "--output", str(export),
                ], check=True, text=True, capture_output=True,
                    env=safe_child_env)
                if consume(export)["envelope"] != returned:
                    raise ValueError("second-process Hermes export mismatch")
                evidence = {
                    "schema": RESULT_SCHEMA,
                    "status": (
                        "MOCK_ONLY_NATIVE_HERMES_MODEL_TURN" if mock_transport
                        else "VERIFIED_NATIVE_HERMES_REAL_MODEL_TURN"),
                    "source_messages": 6,
                    "result_messages": 8,
                    "source_real_model_calls": 2,
                    "new_real_model_calls": (0 if mock_transport else forward.calls),
                    "new_mock_model_calls": (forward.calls if mock_transport else 0),
                    "provider_is_mock": mock_transport,
                    "model": MODEL,
                    "provider_request_sha256": forward.request_sha256,
                    "provider_response_sha256": forward.response_sha256,
                    "answer_sha256": forward.answer_sha256,
                    "provider_reported_cost_usd": forward.reported_cost,
                    "key_period_cap_usd": prior["limit_usd"],
                    "key_period_remaining_usd": prior["remaining_usd"],
                    "key_period_resets": prior["limit_periodically_resets"],
                    "prompt_tokens": forward.tokens_in,
                    "completion_tokens": forward.tokens_out,
                    "native_hermes_agent_run": True,
                    "independent_owl_verification": True,
                    "same_context_preserved": True,
                    "native_tools_executed": 0,
                    "production_asya_touched": False,
                    "private_session_transferred": False,
                    "provider_authenticity_verified": False,
                }
                if output is not None:
                    write_private(output / "source.owlpack", source.read_bytes())
                    write_private(output / "returned.owlpack", archive.read_bytes())
                    write_private(output / "receipt.json", evidence)
                    files = {
                        name: digest((output / name).read_bytes()) for name
                        in ("source.owlpack", "returned.owlpack",
                            "attempt.json", "receipt.json")
                    }
                    write_private(output / "READY.json", {
                        "schema": RESULT_SCHEMA, "files": files,
                        "provider_receipt_unsigned": True,
                        "native_tools_executed": 0,
                    })
                    verify_native_result(output, evidence_directory,
                                         allow_mock=mock_transport)
                print(json.dumps(evidence, sort_keys=True))
                return evidence
            finally:
                db.close()


def verify_native_result(result_directory, source_evidence_directory,
                         *, allow_mock=False):
    """Offline review of a Hermes real-model turn, using genuine first-hop evidence."""
    from workledger.openrouter_two_model_chain import verify_saved
    original = Path(source_evidence_directory)
    proof = verify_saved(original)
    if proof["continued_messages"] != 6:
        raise ValueError("source two-model chain not independently verified")
    folder = Path(result_directory)
    if (folder.is_symlink() or not folder.is_dir() or
            {p.name for p in folder.iterdir()} != RESULT_FILES):
        raise ValueError("invalid third model evidence inventory")
    raw = {}
    for name in RESULT_FILES:
        path = folder / name
        limit = MAX_ZIP_BYTES if name.endswith(".owlpack") else 16384
        if (path.is_symlink() or not path.is_file() or
                path.stat().st_size > limit):
            raise ValueError("unsafe third-model file")
        raw[name] = path.read_bytes()
    expected_source = (original / "second" / "returned.owlpack").read_bytes()
    if raw["source.owlpack"] != expected_source:
        raise ValueError("third model did not use exact two-model OWL source")
    source, original_assets, _ = unpack_bundle(folder / "source.owlpack")
    returned, assets, _ = unpack_bundle(folder / "returned.owlpack")
    if (assets or original_assets or returned["messages"][:6] != source["messages"]
            or len(returned["messages"]) != 8 or
            returned["messages"][6] != {"role": "user", "content": NEXT_GOAL}):
        raise ValueError("Hermes returned altered or incomplete conversation")
    receipt = _decode(raw["receipt.json"])
    attempt = _decode(raw["attempt.json"])
    ready = _decode(raw["READY.json"])
    expected_status = (
        "MOCK_ONLY_NATIVE_HERMES_MODEL_TURN" if allow_mock
        else "VERIFIED_NATIVE_HERMES_REAL_MODEL_TURN")
    if (not isinstance(receipt, dict) or not isinstance(attempt, dict)
            or receipt.get("schema") != RESULT_SCHEMA or
            receipt.get("status") != expected_status or
            receipt.get("provider_is_mock") is not allow_mock or
            receipt.get("source_messages") != 6 or
            receipt.get("result_messages") != 8 or
            receipt.get("source_real_model_calls") != 2 or
            receipt.get("new_real_model_calls") != (0 if allow_mock else 1) or
            receipt.get("new_mock_model_calls") != (1 if allow_mock else 0) or
            receipt.get("native_hermes_agent_run") is not True or
            receipt.get("independent_owl_verification") is not True or
            receipt.get("same_context_preserved") is not True or
            receipt.get("production_asya_touched") is not False or
            receipt.get("private_session_transferred") is not False or
            receipt.get("provider_authenticity_verified") is not False or
            receipt.get("native_tools_executed") != 0 or
            receipt.get("model") != MODEL or
            attempt != {
                "schema": RESULT_SCHEMA, "state": "POST_OUTCOME_UNKNOWN",
                "model": MODEL,
                "request_sha256": receipt.get("provider_request_sha256"),
                "paid_attempts_allowed": 1,
                "automatic_retry": False,
                "tool_permissions": False,
                "private_history_sent": False,
                "provider_is_mock": allow_mock,
            }):
        raise ValueError("third model attempt or receipt semantics mismatch")
    if (digest(returned["messages"][-1]["content"].encode()) !=
            receipt.get("answer_sha256")):
        raise ValueError("Hermes assistant answer hash mismatch")
    for key in ("provider_response_sha256", "provider_request_sha256",
                "answer_sha256"):
        value = receipt.get(key)
        if not isinstance(value, str) or len(value) != 64 or any(
                c not in "0123456789abcdef" for c in value):
            raise ValueError("unrecognized provider evidence hash")
    cap = receipt.get("key_period_cap_usd")
    balance = receipt.get("key_period_remaining_usd")
    if (type(cap) not in (int, float) or type(balance) not in (int, float)
            or not math.isfinite(cap) or not math.isfinite(balance)
            or not 0 < cap <= 50 or not .01 <= balance <= cap
            or type(receipt.get("key_period_resets")) is not bool):
        raise ValueError("third provider key cap receipt invalid")
    cost = receipt.get("provider_reported_cost_usd")
    if type(cost) not in (int, float) or not math.isfinite(cost) or not (
            0 <= cost <= MAX_PROVIDER_COST):
        raise ValueError("third provider cost invalid")
    for key in ("prompt_tokens", "completion_tokens"):
        if type(receipt.get(key)) is not int or receipt[key] < 0:
            raise ValueError("third provider tokens invalid")
    if ready != {
        "schema": RESULT_SCHEMA,
        "files": {name: digest(raw[name]) for name in RESULT_FILES
                  if name != "READY.json"},
        "provider_receipt_unsigned": True,
        "native_tools_executed": 0,
    }:
        raise ValueError("third-model READY hashes invalid")
    return {
        "status": (
            "VERIFIED_HERMES_MOCK_ONLY_EVIDENCE_OFFLINE" if allow_mock
            else "VERIFIED_THIRD_REAL_MODEL_HERMES_EVIDENCE_OFFLINE"),
        "messages": 8, "new_paid_provider_posts": (0 if allow_mock else 1),
        "native_agent_model_call_confirmed_by_local_receipt": True,
        "provider_authenticity_verified": False,
        "production_asya_touched": False,
    }


if __name__ == "__main__":
    if len(sys.argv) != 3 or (
        os.environ.get("OWL_CONFIRM_NATIVE_PAID") != "ONE_SYNTHETIC_CALL"
    ):
        raise SystemExit("usage: hermes_live_real_provider_e2e.py VERIFIED_CHAIN NEW_EVIDENCE_DIRECTORY; explicit ONE_SYNTHETIC_CALL required")
    # Remove the real secret from the subprocess environment before loading
    # any third-party Hermes modules or starting the agent.
    live_key = os.environ.pop("OWL_OPENROUTER_TEST_KEY", "")
    run(sys.argv[1], key=live_key, result_directory=sys.argv[2])
