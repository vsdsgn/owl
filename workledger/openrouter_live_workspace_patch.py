"""One tightly bounded LIVE provider patch into a disposable synthetic OWL workspace.

The language model selects source code; OWL strictly parses an allowlisted AST
and writes exactly one file. No remote secrets/private history/tool commands.
Not native session transfer or a general code-execution engine.
"""
import argparse
import ast
import json
import math
import os
import stat
from pathlib import Path

from .assets import pack_bundle, unpack_bundle
from .openrouter_probe import KEY_ENDPOINT, INFERENCE_ENDPOINT, https_json, _write_new
from .openrouter_task_one_shot import validate_key, project_visible_response
from .portable import canonical, _decode, digest
from .vendor_requests import build_request
from .workspace_patch_receipt import snapshot_before, finish_after, verify_result

SCHEMA = "owl-synthetic-live-workspace-model-1"
MODEL = "google/gemini-3.1-flash-lite"
FIXTURE = "def normalize_task_title(title):\n    return title.strip()\n"
PROMPT = (
    "Fix the normalize_task_title function so that whitespace-only inputs "
    "raise ValueError, while nonempty titles are stripped and returned. "
    "Reply with ONLY one JSON object with exactly the key 'code'. "
    "The value must be the complete Python function (no markdown), matching "
    "this exact logic: def normalize_task_title(title): [newline] "
    "title = title.strip(); if not title: raise ValueError('title required'); "
    "return title. Do not call tools or claim to execute the code. "
    "Synthetic input file (no user data):\n" + FIXTURE
)
ENVELOPE = {
    "schema": "owl-context-envelope-1",
    "source": "synthetic-bounded-live-workspace-test",
    "goal": PROMPT,
    "messages": [{"role": "user", "content": "Fix the tiny synthetic task-title function."}],
    "tool_events": [], "attachments": [],
}
MAX_COST = 0.25


def _body():
    request = build_request(ENVELOPE, "openrouter", MODEL, max_output_tokens=220)
    body = dict(request["body"], stream=False, tool_choice="none",
                reasoning={"enabled": False}, usage={"include": True})
    if len(canonical(body)) > 8192:
        raise ValueError("synthetic source prompt too large")
    return body


def _safe_code(text):
    if not isinstance(text, str) or not 20 < len(text) <= 512:
        raise ValueError("invalid patch length")
    tree = ast.parse(text)
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError("patch must contain one function only")
    function = tree.body[0]
    args = function.args
    if (function.name != "normalize_task_title" or function.decorator_list or
            args.posonlyargs or args.vararg or args.kwarg or args.kwonlyargs or
            args.defaults or args.kw_defaults or len(args.args) != 1 or
            args.args[0].arg != "title" or args.args[0].annotation is not None or
            function.returns is not None or len(function.body) != 3):
        raise ValueError("patch function signature changed")
    assignment, condition, returned = function.body
    if (not isinstance(assignment, ast.Assign) or len(assignment.targets) != 1 or
            not isinstance(assignment.targets[0], ast.Name) or
            assignment.targets[0].id != "title" or
            not isinstance(assignment.value, ast.Call) or
            assignment.value.args or assignment.value.keywords or
            not isinstance(assignment.value.func, ast.Attribute) or
            assignment.value.func.attr != "strip" or
            not isinstance(assignment.value.func.value, ast.Name) or
            assignment.value.func.value.id != "title"):
        raise ValueError("unapproved normalization expression")
    if (not isinstance(condition, ast.If) or condition.orelse or
            not isinstance(condition.test, ast.UnaryOp) or
            not isinstance(condition.test.op, ast.Not) or
            not isinstance(condition.test.operand, ast.Name) or
            condition.test.operand.id != "title" or
            len(condition.body) != 1 or
            not isinstance(condition.body[0], ast.Raise)):
        raise ValueError("unapproved empty-title branch")
    raised = condition.body[0]
    if (raised.cause is not None or
            not isinstance(raised.exc, ast.Call) or raised.exc.keywords or
            len(raised.exc.args) != 1 or
            not isinstance(raised.exc.func, ast.Name) or
            raised.exc.func.id != "ValueError" or
            not isinstance(raised.exc.args[0], ast.Constant) or
            not isinstance(raised.exc.args[0].value, str) or
            not 1 <= len(raised.exc.args[0].value) <= 100):
        raise ValueError("unapproved error condition")
    if (not isinstance(returned, ast.Return) or
            not isinstance(returned.value, ast.Name) or
            returned.value.id != "title"):
        raise ValueError("unapproved return")
    # Semantically only fixed, reviewed operations; output has no imports,
    # subscripts, arbitrary attribute access, process/network/filesystem APIs.
    return text.rstrip() + "\n"


def _response_patch(response):
    if not isinstance(response, dict) or response.get("model") != MODEL:
        raise ValueError("provider model fallback rejected")
    usage = response.get("usage")
    if (not isinstance(usage, dict) or
            type(usage.get("cost")) not in (int, float) or
            not math.isfinite(usage["cost"]) or
            not 0 <= usage["cost"] <= MAX_COST or
            any(type(usage.get(k)) is not int or usage[k] < 0
                for k in ("prompt_tokens", "completion_tokens"))):
        raise ValueError("provider cost or token accounting rejected")
    response, loss = project_visible_response(response, True)
    if loss["reasoning_details_omitted"]:
        raise ValueError("synthetic file test forbids hidden reasoning loss")
    choices = response.get("choices")
    if (not isinstance(choices, list) or len(choices) != 1 or
            choices[0].get("finish_reason") != "stop" or
            not isinstance(choices[0].get("message"), dict)):
        raise ValueError("incomplete provider reply")
    message = choices[0]["message"]
    if (message.get("role") != "assistant" or
            message.get("tool_calls") or message.get("function_call") or
            message.get("refusal") or
            not isinstance(message.get("content"), str)):
        raise ValueError("unapproved provider assistant shape")
    parsed = json.loads(message["content"])
    if not isinstance(parsed, dict) or set(parsed) != {"code"}:
        raise ValueError("provider must produce only one JSON code field")
    code = _safe_code(parsed["code"])
    return code, usage


def _regular(path, maximum=16384):
    p = Path(path)
    if not stat.S_ISREG(p.lstat().st_mode) or p.stat().st_size > maximum:
        raise ValueError("unsafe synthetic evidence file")
    with p.open("rb") as file:
        data = file.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("oversized synthetic evidence file")
    return data


def verify_saved(directory):
    root = Path(directory)
    if (not stat.S_ISDIR(root.lstat().st_mode) or
            {x.name for x in root.iterdir()} != {
                "source.owlpack", "workspace", "snapshot", "result",
                "attempt.json", "receipt.json", "READY.json"
            }):
        raise ValueError("incomplete live workspace evidence")
    envelope, assets, _ = unpack_bundle(root / "source.owlpack")
    if envelope != ENVELOPE or assets:
        raise ValueError("non-synthetic OWL source")
    code = _regular(root / "workspace" / "task_title.py", 1024)
    _safe_code(code.decode("utf-8"))
    proof = verify_result(root / "result")
    if proof["modified"] != 1 or proof["files"] != 1:
        raise ValueError("workspace patch not independently verified")
    after = (root / "result" / "after" / "0000.txt")
    if code != _regular(after, 1024):
        raise ValueError("active workspace does not match verified after image")
    before = _regular(root / "snapshot" / "files" / "0000.txt", 1024)
    if before != FIXTURE.encode():
        raise ValueError("synthetic source altered")
    receipt = _decode(_regular(root / "receipt.json"))
    attempt = _decode(_regular(root / "attempt.json"))
    if (not isinstance(receipt, dict) or
            set(receipt) != {"schema", "model", "request_sha256",
                             "response_sha256", "code_sha256",
                             "reported_cost_usd", "prompt_tokens",
                             "completion_tokens", "source_sha256",
                             "native_session_resumed", "tool_replay",
                             "private_history_sent"} or
            receipt["schema"] != SCHEMA or receipt["model"] != MODEL or
            receipt["request_sha256"] != digest(canonical(_body())) or
            receipt["code_sha256"] != digest(code) or
            receipt["source_sha256"] != digest(_regular(root / "source.owlpack")) or
            receipt["native_session_resumed"] is not False or
            receipt["tool_replay"] is not False or
            receipt["private_history_sent"] is not False or
            type(receipt["reported_cost_usd"]) not in (int, float) or
            not math.isfinite(receipt["reported_cost_usd"]) or
            not 0 <= receipt["reported_cost_usd"] <= MAX_COST or
            any(type(receipt[k]) is not int or receipt[k] < 0
                for k in ("prompt_tokens", "completion_tokens")) or
            not isinstance(attempt, dict) or
            attempt != {"schema": SCHEMA,
                        "request_sha256": digest(canonical(_body())),
                        "state": "POST_OUTCOME_UNKNOWN",
                        "paid_post_attempts_allowed": 1,
                        "no_retry": True}):
        raise ValueError("provider receipt semantics mismatch")
    for field in ("response_sha256", "request_sha256", "code_sha256", "source_sha256"):
        val = receipt[field]
        if not isinstance(val, str) or len(val) != 64 or any(
                c not in "0123456789abcdef" for c in val):
            raise ValueError("invalid receipt hash")
    expected = {"schema": SCHEMA, "files": {
        n: digest(_regular(root / n)) for n in
        ("source.owlpack", "attempt.json", "receipt.json")
    }, "network_permitted": False}
    ready = _decode(_regular(root / "READY.json"))
    if ready != expected:
        raise ValueError("live workspace READY mismatch")
    return {
        "status": "VERIFIED_SYNTHETIC_REAL_MODEL_FILE_PATCH",
        "modified_files": proof["modified"],
        "real_provider_posts_claimed": 1,
        "model": MODEL,
        "provider_reported_cost_usd": receipt["reported_cost_usd"],
        "network_calls_during_verification": 0,
        "native_session_resumed": False,
        "private_history_sent": False,
        "provider_authenticity_verified": False,
    }


def run(key, destination, transport=https_json):
    if not isinstance(key, str) or not key.startswith("sk-or-"):
        raise ValueError("missing dedicated OpenRouter key")
    target = Path(destination)
    if not target.is_absolute() or target.exists() or not target.parent.is_dir():
        raise ValueError("new absolute evidence directory required")
    # Key read is free, and must precede any paid attempt.
    validate_key(transport("GET", KEY_ENDPOINT, key))
    target.mkdir(mode=0o700, exist_ok=False)
    workspace = target / "workspace"
    workspace.mkdir(mode=0o700)
    (workspace / "task_title.py").write_bytes(FIXTURE.encode())
    (workspace / "task_title.py").chmod(0o600)
    pack_bundle(ENVELOPE, {}, target / "source.owlpack")
    (target / "source.owlpack").chmod(0o600)
    snapshot_before(workspace, ["task_title.py"], target / "snapshot")
    body = _body()
    _write_new(target / "attempt.json", {
        "schema": SCHEMA, "request_sha256": digest(canonical(body)),
        "state": "POST_OUTCOME_UNKNOWN",
        "paid_post_attempts_allowed": 1, "no_retry": True,
    })
    # Exactly one paid call: no implicit retry on timeout or malformed output.
    response = transport("POST", INFERENCE_ENDPOINT, key, body)
    code, usage = _response_patch(response)
    # Model data is constrained to a single reviewed AST shape; only a
    # synthetically-created file is changed. No model-generated shell runs.
    (workspace / "task_title.py").write_bytes(code.encode())
    finish_after(workspace, target / "snapshot", target / "result")
    _write_new(target / "receipt.json", {
        "schema": SCHEMA, "model": MODEL,
        "request_sha256": digest(canonical(body)),
        "response_sha256": digest(canonical(response)),
        "code_sha256": digest(code.encode()),
        "reported_cost_usd": usage["cost"],
        "prompt_tokens": usage["prompt_tokens"],
        "completion_tokens": usage["completion_tokens"],
        "source_sha256": digest(_regular(target / "source.owlpack")),
        "native_session_resumed": False, "tool_replay": False,
        "private_history_sent": False,
    })
    _write_new(target / "READY.json", {
        "schema": SCHEMA,
        "files": {name: digest(_regular(target / name))
                  for name in ("source.owlpack", "attempt.json", "receipt.json")},
        "network_permitted": False,
    })
    return verify_saved(target)


def main():
    cli = argparse.ArgumentParser(prog="owl-real-file-patch")
    cli.add_argument("new_output_directory")
    cli.add_argument("--confirm-one-paid-call", action="store_true")
    cli.add_argument("--verify-only", action="store_true")
    args = cli.parse_args()
    if args.verify_only:
        result = verify_saved(args.new_output_directory)
    else:
        if not args.confirm_one_paid_call:
            cli.error("explicit single paid-call confirmation required")
        result = run(os.environ.pop("OWL_OPENROUTER_TEST_KEY", ""),
                     args.new_output_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
