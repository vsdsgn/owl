"""Crash-safe, conservative model-chain journal.

An interrupted in-flight request is NEVER automatically retried: without
a provider-side idempotency receipt its outcome is unknown.
"""
from .budget import enforce_budget
from .openrouter import ALLOWED_MODELS, SYNTHETIC_TASK, infer
from .portable import pack, unpack
from .preflight import preflight
from .pricing import check_pre_request
from .locking import journal_lock
from pathlib import Path

SCHEMA = "owl-run-journal-1"
PHASES = ("ready", "in_flight", "blocked", "done")

def _validate(state):
    if not isinstance(state, dict) or state.get("schema") != SCHEMA:
        raise ValueError("invalid journal schema")
    models = state.get("models")
    if not isinstance(models, list) or not models or len(models) > 3 or any(m not in ALLOWED_MODELS for m in models):
        raise ValueError("invalid journal models")
    steps = state.get("steps")
    messages = state.get("messages")
    if not isinstance(steps, list) or not isinstance(messages, list) or len(steps) > len(models):
        raise ValueError("invalid journal transcript")
    if len(messages) != len(steps) + 1 or messages[0] != {"role": "user", "content": SYNTHETIC_TASK}:
        raise ValueError("journal message mismatch")
    if any(not isinstance(m, dict) or m.get("role") != "assistant" or not isinstance(m.get("content"), str) for m in messages[1:]):
        raise ValueError("journal response mismatch")
    for i, step in enumerate(steps):
        if not isinstance(step, dict) or step.get("model") != models[i] or step.get("status") != "inferred" or step.get("transport") not in ("mock", "openrouter"):
            raise ValueError("journal step mismatch")
    if state.get("next_index") != len(steps) or state.get("phase") not in PHASES:
        raise ValueError("journal cursor mismatch")
    if state["phase"] == "done" and len(steps) != len(models):
        raise ValueError("premature completion")
    if state["phase"] == "ready" and len(steps) == len(models):
        raise ValueError("missing done marker")
    enforce_budget(steps)
    return state

def create_journal(destination, models=ALLOWED_MODELS):
    models = list(models)
    preflight(models)
    state = {"schema": SCHEMA, "models": models, "messages": [{"role": "user", "content": SYNTHETIC_TASK}], "steps": [], "next_index": 0, "phase": "ready"}
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with journal_lock(destination):
        if destination.exists():
            raise FileExistsError("journal already exists; refusing to overwrite progress")
        pack(state, destination)
    return _validate(state)

def inspect_journal(path):
    state, _ = unpack(path)
    return _validate(state)

def _advance_unlocked(path, *, execute=False, transport=None):
    state = inspect_journal(path)
    if state["phase"] != "ready":
        raise RuntimeError("journal requires manual review or is complete: " + state["phase"])
    if not execute:
        return {"status": "dry_run", "next_model": state["models"][state["next_index"]]}
    readiness = preflight(state["models"], execute=True)
    if not readiness["ready"]:
        raise RuntimeError("live chain blocked: " + readiness["reason"])
    model = state["models"][state["next_index"]]
    # No chargeable request is attempted without a fresh public price quote.
    quote = check_pre_request(model, state["messages"], state["steps"]) if transport is None else None
    # Persist attempt marker BEFORE invoking a possibly chargeable provider.
    state["phase"] = "in_flight"
    pack(state, path)
    try:
        result = infer(model, state["messages"], execute=True, transport=transport)
        if not result["executed"]:
            raise ValueError("provider did not execute")
        next_step = {"model": model, "status": "inferred", "transport": "mock" if transport is not None else "openrouter", "usage": result["usage"]}
        if quote is not None:
            next_step["estimated_upper_usd"] = quote["estimated_upper_usd"]
        enforce_budget(state["steps"] + [next_step])
        state["messages"].append({"role": "assistant", "content": result["content"]})
        state["steps"].append(next_step)
        state["next_index"] = len(state["steps"])
        state["phase"] = "done" if state["next_index"] == len(state["models"]) else "ready"
        pack(state, path)
        return {"status": state["phase"], "completed": state["next_index"], "model": model, "transport": next_step["transport"]}
    except Exception:
        # Do not persist raw provider exception text; it may contain secrets.
        state["phase"] = "blocked"
        pack(state, path)
        raise

def advance_journal(path, *, execute=False, transport=None):
    with journal_lock(path):
        return _advance_unlocked(path, execute=execute, transport=transport)
